# Assets and rights

A file from the internet has an owner until its license says otherwise. Record the origin when the
file arrives; nobody can reconstruct it a month later.

## What the common licenses ask for

| License | Credit | Commercial use | Changed version | Remember |
| --- | --- | --- | --- | --- |
| CC0 | No | Yes | Yes | Record the source anyway, to be able to prove it |
| CC BY | Yes | Yes | Yes | Name, title, link, license, and what you changed |
| CC BY-SA | Yes | Yes | Same license | An adapted model must be shared under the same license |
| CC BY-NC | Yes | No | Yes | An advertisement or a client project is commercial |
| CC BY-ND | Yes | Yes | No | Unusable when it must be cut, converted, or relit |
| MIT, BSD, Apache-2.0 | Yes | Yes | Yes | Ship the license text; common for code and some models |
| ODbL (OpenStreetMap) | Yes | Yes | Same license for the data | Show "© OpenStreetMap contributors" near the picture |
| A shop's or service's own terms | Read them | Read them | Read them | Keep a dated copy of the terms |

This table is a summary for choosing assets, not legal advice. Where to look for them, and which sites add
terms of their own, is in [outside-assets.md](outside-assets.md).

## Register

Keep `register.json` next to the assets and add the entry in the same step as the file:

```json
{
  "assets": [
    {
      "file": "textures/oak_*.webp",
      "title": "Oak veneer",
      "author": "Name of the maker",
      "source": "https://example.com/oak",
      "license": "CC-BY-4.0",
      "retrieved": "2026-01-31",
      "changes": "resized to 1024 pixels, converted to WebP"
    }
  ]
}
```

`python3 <this skill>/scripts/asset_register.py check register.json --assets assets/` reports files
without an entry, entries without a file, missing fields, and licenses that forbid the use.
`credits register.json` prints the lines for the page or caption. Both only read.

For work without a public license use one of these names: `LicenseRef-Own`, `LicenseRef-Purchased`
(add `proof` and `terms`), `LicenseRef-Terms` (add `terms`), `LicenseRef-Permission` (add `proof`),
`LicenseRef-Generated` (add `terms`). In `proof`, write where the receipt or letter is kept, not its
content, because the register is usually public. Set `"credit": true` when the seller asks for one.

## Rights that a license does not cover

- **People and vehicles.** Remove faces and number plates from photos and scans, or get consent.
- **Private interiors.** A scan of an inhabited room shows belongings and documents. Ask first.
- **Brands and designs.** Logos, cars, and furniture can be protected although the model is free.
- **Buildings by others.** Ask the client who may publish pictures of the design.
- **Map and height data.** Read the license before downloading; some maps forbid derived models.
- **Generated images and models.** Rights depend on the plan at the moment of creation. Some free
  plans publish the result or forbid commercial use. Record the plan's terms page and the date.
