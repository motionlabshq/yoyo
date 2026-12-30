# Yoyo brand assets

- `yoyo-logo.png` - original supplied Yoyo brand sheet (1600 x 1000).
- `yoyo-banner-light.png` - cropped 720 x 360 light banner (black mark + wordmark on #f4f4f4).
- `yoyo-banner-dark.png` - cropped 720 x 360 dark banner (white mark + wordmark on black).
- `yoyo-mark.png` - square 512 x 512 "y" icon mark derived from the brand sheet.

`README.md` and `docs/README.md` use `<picture>` with `prefers-color-scheme` to switch between the two banners automatically.

Derived runtime assets (generated from `yoyo-mark.png`, not hand-edited):

- `yoyo/platform/yoyo.ico` - multi-size Windows application/tray icon.
- `yoyo/platform/icon-256.png`, `yoyo/platform/icon-64.png` - tray/fallback PNG icons.
- `yoyo/web/static/yoyo-mark.png` - header brand mark.
- `yoyo/web/static/favicon.ico` - browser tab icon.

When updating the logo, regenerate the derived icons from the square mark crop in `yoyo-logo.png` so the app, tray, and web UI stay consistent.
