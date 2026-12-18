import 'package:image_picker/image_picker.dart';

import '../api/api_client.dart';

/// Opens the camera (or the gallery) and returns the photo exactly as stored: no resizing and no
/// re-compression, so the EXIF capture time, camera and GPS reach the authenticity checks.
typedef PhotoPicker = Future<UploadFile?> Function({required bool camera});

Future<UploadFile?> pickPhoto({required bool camera}) async {
  final file = await ImagePicker().pickImage(
    source: camera ? ImageSource.camera : ImageSource.gallery,
    requestFullMetadata: true,
  );
  if (file == null) return null;
  return UploadFile(file.name, await file.readAsBytes());
}
