import 'dart:typed_data';

/// Quick look for GPS coordinates in a photo's EXIF, so the app can warn before sending.
/// The server makes the real decision. Returns true / false for JPEG files it could read,
/// and null when it cannot tell (other formats or unusual files) – then the app does not block.
bool? hasGpsLocation(Uint8List bytes) {
  try {
    if (bytes.length < 4 || bytes[0] != 0xFF || bytes[1] != 0xD8) return null; // not a JPEG
    var pos = 2;
    while (pos + 4 <= bytes.length) {
      if (bytes[pos] != 0xFF) return null;
      final marker = bytes[pos + 1];
      if (marker == 0xD9 || marker == 0xDA) break; // end of image / start of picture data: no EXIF found
      final length = (bytes[pos + 2] << 8) | bytes[pos + 3];
      if (length < 2 || pos + 2 + length > bytes.length) return null;
      final start = pos + 4;
      if (marker == 0xE1 && length >= 8 && _isExifHeader(bytes, start)) {
        return _tiffHasGps(ByteData.sublistView(bytes, start + 6, pos + 2 + length));
      }
      pos += 2 + length;
    }
    return false; // a JPEG without EXIF has no location
  } catch (_) {
    return null;
  }
}

bool _isExifHeader(Uint8List b, int i) =>
    b[i] == 0x45 && b[i + 1] == 0x78 && b[i + 2] == 0x69 && b[i + 3] == 0x66 && b[i + 4] == 0 && b[i + 5] == 0;

bool? _tiffHasGps(ByteData tiff) {
  final order = tiff.getUint16(0);
  final Endian endian;
  if (order == 0x4949) {
    endian = Endian.little;
  } else if (order == 0x4D4D) {
    endian = Endian.big;
  } else {
    return null;
  }
  final ifd0 = tiff.getUint32(4, endian);
  final gpsOffset = _findTag(tiff, ifd0, 0x8825, endian);
  if (gpsOffset == null) return false;
  final hasLat = _findTag(tiff, gpsOffset, 0x0002, endian) != null;
  final hasLon = _findTag(tiff, gpsOffset, 0x0004, endian) != null;
  if (!hasLat || !hasLon) return false;
  final lat = _rationalTriple(tiff, _findTag(tiff, gpsOffset, 0x0002, endian)!, endian);
  final lon = _rationalTriple(tiff, _findTag(tiff, gpsOffset, 0x0004, endian)!, endian);
  if (lat == 0 && lon == 0) return false; // 0,0 is what some phones write without a GPS fix
  return true;
}

/// The value (or value offset) of [tag] in the IFD at [offset], or null when the tag is absent.
int? _findTag(ByteData tiff, int offset, int tag, Endian endian) {
  final count = tiff.getUint16(offset, endian);
  for (var i = 0; i < count; i++) {
    final entry = offset + 2 + i * 12;
    if (tiff.getUint16(entry, endian) == tag) return tiff.getUint32(entry + 8, endian);
  }
  return null;
}

/// Sum of a degrees/minutes/seconds rational triple (only used to spot 0,0).
double _rationalTriple(ByteData tiff, int offset, Endian endian) {
  var total = 0.0;
  for (var i = 0; i < 3; i++) {
    final num = tiff.getUint32(offset + i * 8, endian);
    final den = tiff.getUint32(offset + i * 8 + 4, endian);
    if (den != 0) total += num / den;
  }
  return total;
}
