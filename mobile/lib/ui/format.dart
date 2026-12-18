// Small display helpers. Every AI figure shown in the app goes through [pct].

String pct(num? value, {int digits = 0}) {
  if (value == null) return '–';
  return '${(value * 100).toStringAsFixed(digits)}%';
}

/// "18500.00" -> "₹18,500.00" with Indian digit grouping (₹12,34,567.50).
String money(String? amount) {
  if (amount == null || amount.isEmpty) return '–';
  final negative = amount.startsWith('-');
  final parts = (negative ? amount.substring(1) : amount).split('.');
  var whole = parts[0];
  final paise = parts.length > 1 ? parts[1].padRight(2, '0').substring(0, 2) : '00';
  if (whole.length > 3) {
    final last3 = whole.substring(whole.length - 3);
    var rest = whole.substring(0, whole.length - 3);
    final groups = <String>[];
    while (rest.length > 2) {
      groups.insert(0, rest.substring(rest.length - 2));
      rest = rest.substring(0, rest.length - 2);
    }
    if (rest.isNotEmpty) groups.insert(0, rest);
    whole = '${groups.join(',')},$last3';
  }
  return '${negative ? '-' : ''}₹$whole.$paise';
}

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/// "2026-12-16T19:02:43.010526+00:00" -> "16 Dec, 19:02" (local time).
String shortDateTime(String? iso) {
  if (iso == null) return '–';
  final d = DateTime.tryParse(iso);
  if (d == null) return iso;
  final l = d.isUtc ? d.toLocal() : d;
  final hh = l.hour.toString().padLeft(2, '0');
  final mm = l.minute.toString().padLeft(2, '0');
  return '${l.day} ${_months[l.month - 1]}, $hh:$mm';
}

String shortDate(String? iso) {
  if (iso == null) return '–';
  final d = DateTime.tryParse(iso);
  if (d == null) return iso;
  return '${d.day} ${_months[d.month - 1]} ${d.year}';
}
