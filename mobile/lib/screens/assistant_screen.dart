import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/theme.dart';

/// Opens a page named in an answer ("my_payments", "review", ...). Returns false when the app has no such screen.
typedef OpenPage = bool Function(String page);

/// "Ask VastuNetra": type a question in English, get an answer built only from the project's real data.
class AssistantScreen extends StatefulWidget {
  const AssistantScreen({super.key, required this.session, this.onOpenPage, this.standalone = false});

  final Session session;
  final OpenPage? onOpenPage;

  /// true when pushed as its own page (Worker home) - adds an app bar.
  final bool standalone;

  @override
  State<AssistantScreen> createState() => _AssistantScreenState();
}

class _Message {
  _Message.you(this.text) : reply = null;
  _Message.bot(this.reply) : text = null;
  final String? text;
  final Json? reply;
}

class _AssistantScreenState extends State<AssistantScreen> {
  final _input = TextEditingController();
  final _scroll = ScrollController();
  final _messages = <_Message>[];
  List<String> _suggestions = const [];
  Json? _context;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadStatus();
  }

  @override
  void dispose() {
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _loadStatus() async {
    try {
      final s = await widget.session.api.assistantStatus();
      if (mounted) setState(() => _suggestions = (s['suggestions'] as List? ?? const []).cast<String>());
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  void _toEnd() => WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_scroll.hasClients) _scroll.jumpTo(_scroll.position.maxScrollExtent);
      });

  Future<void> _ask(String question, {String? intent, Json? context, String? label}) async {
    final q = question.trim();
    if (q.isEmpty || _busy) return;
    setState(() {
      _busy = true;
      _error = null;
      _messages.add(_Message.you(label ?? q));
      _input.clear();
    });
    _toEnd();
    try {
      final ctx = context == null ? _context : {...?_context, ...context};
      final reply = await widget.session.api.assistantAsk(q, context: ctx, intent: intent);
      _context = {...(reply['context'] as Json? ?? const {}), 'reuse_area': reply['area'] != null};
      if (!mounted) return;
      setState(() => _messages.add(_Message.bot({...reply, 'question': q})));
      final link = reply['link'] as Json?;
      if (link != null && link['auto'] == true) widget.onOpenPage?.call(link['page'] as String);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
      _toEnd();
    }
  }

  void _no() {
    setState(() {
      _messages.add(_Message.you('No'));
      _messages.add(_Message.bot({
        'answer': 'Okay. Please ask again in other words, or pick one of the suggestions.',
        'lines': const [], 'sources': const [], 'choices': const [],
      }));
    });
    _toEnd();
  }

  @override
  Widget build(BuildContext context) {
    final body = Column(children: [
      Expanded(
        child: ListView(controller: _scroll, padding: const EdgeInsets.fromLTRB(16, 16, 16, 8), children: [
          Text('Answers come only from your live project data. I can read, never change anything.',
              style: TextStyle(color: VN.muted, fontSize: 14)),
          const SizedBox(height: 12),
          if (_messages.isEmpty && _suggestions.isNotEmpty) ...[
            Text('Try asking:', style: TextStyle(color: VN.muted, fontSize: 14)),
            const SizedBox(height: 8),
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final s in _suggestions)
                OutlinedButton(onPressed: _busy ? null : () => _ask(s), child: Text(s)),
            ]),
          ],
          for (final m in _messages)
            m.reply == null ? _YouBubble(m.text!) : _Answer(
              reply: m.reply!, busy: _busy, onOpenPage: widget.onOpenPage,
              onYes: (intent) => _ask(m.reply!['question'] as String, intent: intent, label: 'Yes'),
              onNo: _no,
              onChoice: (c) => _ask((c['text'] as String?) ?? (m.reply!['question'] as String),
                  context: c['context'] as Json?, label: c['label'] as String),
            ),
          if (_busy)
            Padding(padding: const EdgeInsets.symmetric(vertical: 8),
                child: Text('Looking it up…', style: TextStyle(color: VN.muted))),
        ]),
      ),
      if (_error != null)
        Container(
          width: double.infinity, margin: const EdgeInsets.fromLTRB(16, 0, 16, 8), padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(color: VN.badBg, borderRadius: BorderRadius.circular(VN.r1)),
          child: Text(_error!, style: TextStyle(color: VN.badFg)),
        ),
      SafeArea(
        top: false,
        child: Container(
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 12),
          decoration: BoxDecoration(color: VN.panel, border: Border(top: BorderSide(color: VN.line))),
          child: Row(children: [
            Expanded(
              child: TextField(
                controller: _input,
                maxLength: 300,
                textInputAction: TextInputAction.send,
                onSubmitted: (v) => _ask(v),
                decoration: const InputDecoration(
                    hintText: 'e.g. How much was spent on RCC?', counterText: '', labelText: 'Your question'),
              ),
            ),
            const SizedBox(width: 8),
            FilledButton(onPressed: _busy ? null : () => _ask(_input.text), child: const Text('Ask')),
          ]),
        ),
      ),
    ]);
    if (!widget.standalone) return body;
    return Scaffold(appBar: AppBar(title: const Text('Ask VastuNetra')), body: body);
  }
}

class _YouBubble extends StatelessWidget {
  const _YouBubble(this.text);
  final String text;

  @override
  Widget build(BuildContext context) => Align(
        alignment: Alignment.centerRight,
        child: Container(
          margin: const EdgeInsets.only(top: 10, bottom: 4, left: 48),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          decoration: BoxDecoration(color: VN.ink, borderRadius: BorderRadius.circular(VN.r1)),
          child: Text(text, style: TextStyle(color: VN.onPrimary)),
        ),
      );
}

class _Answer extends StatelessWidget {
  const _Answer({required this.reply, required this.busy, required this.onYes, required this.onNo,
      required this.onChoice, this.onOpenPage});

  final Json reply;
  final bool busy;
  final void Function(String intent) onYes;
  final VoidCallback onNo;
  final void Function(Json choice) onChoice;
  final OpenPage? onOpenPage;

  @override
  Widget build(BuildContext context) {
    final lines = (reply['lines'] as List? ?? const []).cast<String>();
    final sources = (reply['sources'] as List? ?? const []).cast<String>();
    final choices = (reply['choices'] as List? ?? const []).cast<Json>();
    final confirm = reply['confirm'] as Json?;
    final link = reply['link'] as Json?;
    final note = reply['note'] as String?;
    final understood = reply['understood'] as String?;
    return Container(
      margin: const EdgeInsets.only(top: 10, bottom: 4, right: 8),
      padding: const EdgeInsets.only(left: 12, top: 2, bottom: 2),
      decoration: BoxDecoration(border: Border(left: BorderSide(color: VN.chalk, width: 3))),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(reply['answer'] as String, style: TextStyle(fontWeight: FontWeight.w600, color: VN.ink, fontSize: 16)),
        for (final l in lines)
          Padding(padding: const EdgeInsets.only(top: 4), child: Text('• $l', style: TextStyle(color: VN.ink2))),
        if (note != null)
          Container(
            margin: const EdgeInsets.only(top: 8), padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(color: VN.warnBg, borderRadius: BorderRadius.circular(VN.r1)),
            child: Text(note, style: TextStyle(color: VN.warnFg, fontSize: 14)),
          ),
        if (confirm != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Wrap(spacing: 8, children: [
              FilledButton(onPressed: busy ? null : () => onYes(confirm['intent'] as String), child: const Text('Yes')),
              OutlinedButton(onPressed: busy ? null : onNo, child: const Text('No')),
            ]),
          ),
        if (choices.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Wrap(spacing: 8, runSpacing: 8, children: [
              for (final c in choices)
                OutlinedButton(onPressed: busy ? null : () => onChoice(c), child: Text(c['label'] as String)),
            ]),
          ),
        if (understood != null || sources.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text([
              if (understood != null) 'Understood: $understood',
              if (sources.isNotEmpty) 'From: ${sources.join('; ')}',
            ].join(' · '), style: TextStyle(color: VN.muted, fontSize: 12.5)),
          ),
        if (link != null && onOpenPage != null && link['auto'] != true)
          TextButton(
            onPressed: () {
              if (!onOpenPage!(link['page'] as String)) {
                ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('This page is on the website.')));
              }
            },
            child: Text(link['label'] as String),
          ),
      ]),
    );
  }
}
