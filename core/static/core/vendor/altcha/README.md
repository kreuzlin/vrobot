# ALTCHA widget (vendored)

- Package: [`altcha`](https://www.npmjs.com/package/altcha) 3.6.0, MIT license
  (`LICENSE`).
- File: `dist/main/altcha.min.js` from the npm tarball, unchanged (styles and
  proof-of-work workers are bundled; no external requests).
- Tarball integrity (npm `dist.integrity`):
  `sha512-Q219oO6EbpXm6yZv5E1aprDaiYea76tQFTc/IqlzRgdCyWhyGPR5x/PcEeOyp2fR8sCMON/FTnhwb9tjVYmpAA==`
- German texts and configuration: `core/static/core/js/altcha-setup.js`.
  The server side is `contact/altcha.py` (ADR 0015).

To update: download the new tarball from the npm registry, check its
integrity against `npm view altcha@<version> dist.integrity`, replace
`altcha.min.js` and `LICENSE`, update this file, and test the contact form
in a browser.
