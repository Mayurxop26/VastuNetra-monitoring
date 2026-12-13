"""Module 4 - analysis jobs, worker processing, results, permissions.

The pipeline is replaced by a test stand-in (it only exists in tests) so these tests
check the job/queue/API logic without downloading ML models. The real pipeline is
tested in ai/tests.
"""
from types import SimpleNamespace

import pytest
from conftest import assert_error
from test_images import make_image, site, tmp_uploads, upload  # noqa: F401 - fixtures

from app.extensions import db
from app.models import AnalysisJob, AnalysisResult, Comparison, SiteImage
from app.services import analysis_service

PNG_1PX = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
           b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


class StubPipeline:
    """Test stand-in that records its inputs and returns a fixed, clearly-labelled output."""

    def __init__(self, confidence=0.82, fail=False):
        self.confidence, self.fail, self.calls = confidence, fail, []

    def run(self, previous_bytes, current_bytes, weights):
        self.calls.append((previous_bytes, current_bytes, weights))
        if self.fail:
            raise RuntimeError("model exploded")
        review = self.confidence < 0.6
        return SimpleNamespace(
            detected_stage="plastering", previous_detected_stage="brickwork",
            progress_estimate=57.5, progress_delta=15.0, confidence=self.confidence,
            needs_manual_review=review,
            message="Requires manual verification" if review else "Confidence above threshold.",
            change_regions=[{"bbox": {"x": 1, "y": 2, "width": 3, "height": 4}, "area_fraction": 0.1}],
            heatmap_png=PNG_1PX,
            model_versions={"segmentation": {"model": "test/stub"}, "classifier": {"model": "test/stub"}},
            raw={"progress": {"current": {"formula": "5×1 + 10×1 + 20×1 + 15×1 + 15×0.5 = 57.5"}},
                 "confidence": {"components": {"classification": 0.9}, "threshold": 0.6,
                                "reasons": [] if not review else ["Stage prediction is uncertain."]},
                 "comparison": {"ssim_mean": 0.7, "changed_fraction": 0.2, "notes": []},
                 "alignment": {"success": True, "reason": None}},
        )


@pytest.fixture
def pair(client, site):  # noqa: F811
    res = upload(client, site, current=make_image(), previous=make_image())
    return res.get_json()


def test_upload_with_comparison_queues_job_without_running_it(pair):
    job = pair["analysis_job"]
    assert job["status"] == "queued" and job["comparison_id"] == pair["comparison"]["id"]
    assert AnalysisResult.query.count() == 0


def test_upload_without_comparison_queues_nothing(client, site):  # noqa: F811
    assert upload(client, site, current=make_image()).get_json()["analysis_job"] is None
    assert AnalysisJob.query.filter_by(kind="progress").count() == 0


def test_auto_analyse_can_be_disabled(app, client, site):  # noqa: F811
    app.config["AI_AUTO_ANALYSE"] = False
    assert upload(client, site, current=make_image(), previous=make_image()).get_json()["analysis_job"] is None


def test_worker_processes_job_and_stores_result(client, site, pair, tmp_uploads):  # noqa: F811
    stub = StubPipeline()
    job = analysis_service.process_next(stub)
    assert job.status == "completed" and job.attempts == 1 and job.finished_at
    prev_bytes, cur_bytes, weights = stub.calls[0]
    assert weights == {"excavation": 5, "foundation": 10, "rcc_structure": 20, "brickwork": 15,
                       "plastering": 15, "flooring": 12, "painting": 13, "finishing": 10}
    assert prev_bytes != cur_bytes

    comparison = db.session.get(Comparison, pair["comparison"]["id"])
    assert comparison.status == "analysed"
    assert db.session.get(SiteImage, pair["comparison"]["current_image"]["id"]).status == "analysed"
    result = AnalysisResult.query.one()
    assert (tmp_uploads / result.heatmap_path).read_bytes() == PNG_1PX
    assert analysis_service.process_next(stub) is None  # queue empty

    body = client.get(f"/api/comparisons/{comparison.id}/analysis", headers=site["h"]["worker"]).get_json()
    assert body["comparison_status"] == "analysed" and body["job"]["status"] == "completed"
    r = body["result"]
    assert r["detected_stage"] == "plastering" and r["detected_stage_label"] == "Plastering"
    assert r["progress_estimate"] == 57.5 and r["progress_delta"] == 15.0
    assert r["needs_manual_review"] is False and r["progress_source"] == "ai_estimate"
    assert r["progress_calculation"]["current"]["formula"].endswith("57.5")
    assert "raw" not in r

    full = client.get(f"/api/analysis/results/{r['id']}", headers=site["h"]["eng"]).get_json()["result"]
    assert "raw" in full
    hm = client.get(r["heatmap_url"], headers=site["h"]["worker"])
    assert hm.status_code == 200 and hm.mimetype == "image/png" and hm.data == PNG_1PX


def test_low_confidence_requires_manual_verification(client, site, pair):  # noqa: F811
    analysis_service.process_next(StubPipeline(confidence=0.31))
    r = client.get(f"/api/comparisons/{pair['comparison']['id']}/analysis",
                   headers=site["h"]["pm"]).get_json()["result"]
    assert r["needs_manual_review"] is True and r["message"] == "Requires manual verification"
    assert r["reasons"]


def test_ai_does_not_change_manual_stage_status(client, site, pair):  # noqa: F811
    before = client.get(f"/api/areas/{site['aid']}", headers=site["h"]["pm"]).get_json()["area"]
    analysis_service.process_next(StubPipeline())
    after = client.get(f"/api/areas/{site['aid']}", headers=site["h"]["pm"]).get_json()["area"]
    assert before["stages"] == after["stages"] and before["progress_percent"] == after["progress_percent"]


def test_human_review_decision_is_not_overwritten(client, site, pair):  # noqa: F811
    res = client.patch(f"/api/images/{pair['comparison']['current_image']['id']}/status", headers=site["h"]["pm"],
                       json={"status": "approved"})
    assert res.status_code == 200
    analysis_service.process_next(StubPipeline())
    assert db.session.get(SiteImage, pair["comparison"]["current_image"]["id"]).status == "approved"


def test_failed_job_stores_no_result(client, site, pair, tmp_uploads):  # noqa: F811
    job = analysis_service.process_next(StubPipeline(fail=True))
    assert job.status == "failed" and "model exploded" in job.error
    assert AnalysisResult.query.count() == 0
    assert db.session.get(Comparison, pair["comparison"]["id"]).status == "failed"
    assert not (tmp_uploads / "analysis").exists()
    body = client.get(f"/api/comparisons/{pair['comparison']['id']}/analysis", headers=site["h"]["eng"]).get_json()
    assert body["result"] is None and body["job"]["status"] == "failed"


def test_start_analysis_dedupes_and_reruns(client, site, pair):  # noqa: F811
    cid = pair["comparison"]["id"]
    res = client.post(f"/api/comparisons/{cid}/analysis", headers=site["h"]["eng"])
    assert res.status_code == 200 and res.get_json()["created"] is False  # already queued from upload
    analysis_service.process_next(StubPipeline())

    res = client.post(f"/api/comparisons/{cid}/analysis", headers=site["h"]["eng"])
    assert res.status_code == 202 and res.get_json()["created"] is True
    job_id = res.get_json()["job"]["id"]
    status = client.get(f"/api/analysis/jobs/{job_id}", headers=site["h"]["worker"]).get_json()["job"]
    assert status["status"] == "queued"
    analysis_service.process_next(StubPipeline(confidence=0.4))
    latest = client.get(f"/api/comparisons/{cid}/analysis", headers=site["h"]["eng"]).get_json()["result"]
    assert latest["job_id"] == job_id and latest["confidence"] == 0.4
    assert AnalysisResult.query.count() == 2  # history kept


def test_worker_role_cannot_start_analysis(client, site, pair):  # noqa: F811
    assert_error(client.post(f"/api/comparisons/{pair['comparison']['id']}/analysis", headers=site["h"]["worker"]),
                 403)


def test_outsiders_get_404(client, site, pair):  # noqa: F811
    cid = pair["comparison"]["id"]
    job_id = pair["analysis_job"]["id"]
    analysis_service.process_next(StubPipeline())
    rid = AnalysisResult.query.one().id
    h = site["h"]["outsider"]
    for res in (client.post(f"/api/comparisons/{cid}/analysis", headers=h),
                client.get(f"/api/comparisons/{cid}/analysis", headers=h),
                client.get(f"/api/analysis/jobs/{job_id}", headers=h),
                client.get(f"/api/analysis/results/{rid}", headers=h),
                client.get(f"/api/analysis/results/{rid}/heatmap", headers=h)):
        assert_error(res, 404)
    assert_error(client.get("/api/analysis/jobs/999", headers=site["h"]["admin"]), 404)
    assert_error(client.get(f"/api/comparisons/{cid}/analysis"), 401)


def test_requeue_running_after_crash(pair):
    job = analysis_service.claim_next_job(("progress",))
    assert job.status == "running"
    assert analysis_service.claim_next_job(("progress",)) is None
    assert analysis_service.requeue_running() == 1
    assert db.session.get(AnalysisJob, job.id).status == "queued"


def test_ai_worker_cli_once(app, pair):
    from test_authenticity import StubChecker

    app.config["AI_PIPELINE_FACTORY"] = StubPipeline
    app.config["AI_AUTHENTICITY_FACTORY"] = StubChecker
    out = app.test_cli_runner().invoke(args=["ai-worker", "--once"])
    assert out.exit_code == 0, out.output
    assert "completed" in out.output and "Queue empty." in out.output


def test_ai_worker_cli_reports_model_load_failure(app, pair):
    def broken():
        raise OSError("weights not found")

    app.config["AI_PIPELINE_FACTORY"] = broken
    out = app.test_cli_runner().invoke(args=["ai-worker", "--once"])
    assert out.exit_code != 0 and "weights not found" in out.output
    assert AnalysisJob.query.filter_by(kind="progress").one().status == "queued"
