HX TradeOS frontend vendor (local only, no CDN)

- echarts.min.js — data dashboard charts

Acceptance:
  rg -n "createApp\(|vue\.global|unpkg\.com|cdn\.jsdelivr" frontend --glob "!**/vendor/**"