# Darkmatter Mono

A variable monospace for code, cut from Inter, with optical sizes, nine weights and an adjustable width. Try it at [dm.sh/products/mono](https://dm.sh/products/mono).

## Table of Contents

- [Background](#background)
- [Install](#install)
- [Usage](#usage)
  - [Width](#width)
  - [Wide letters next to narrow ones](#wide-letters-next-to-narrow-ones)
  - [Build](#build)
- [Contributing](#contributing)
- [License](#license)

## Background

The font began as Inter in a fixed cell. Since 2.0 it is drawn for code. The numbers come from measuring PT Mono, Source Code Pro, Monaspace Neon and Xenon, and Anonymous Pro. Small letters and digits come closest to Source Code Pro, capitals and brackets to Monaspace Neon.

- The cell is 1.2 times as wide as the x-height is tall, as in those fonts. That leaves room around the letters.
- Slabs fill the cells of `i`, `j`, `l`, `1` and `I`, and tell them apart. `f` and `r` have long arms instead.
- Brackets and braces are wider and a little bolder than in Inter, and dots, commas and operators are larger.
- `0` has a slash. Dots, commas and quotes are round.
- The shapes follow the text size. The cell is 0.6 em wide up to 14 px and narrows to 0.55 em at 32 px.
- All nine weights have the same cell, so bold never shifts a column.

## Install

With [Nix](https://nixos.org), this installs the font for the current user:

```sh
nix run github:darkmatter/mono
```

Without Nix, install the two `.ttf` files in [`fonts/`](fonts). In a NixOS or nix-darwin configuration, add the flake's default package to `fonts.packages`.

For the web, copy [`fonts/web/`](fonts/web) into the site, without its `glyphs/` folder, and load the stylesheet:

```css
@import "./fonts/web/index.css";
```

There is one file per alphabet, and a browser downloads only what the page shows. Plain English text needs 0.3 MB, and 0.4 MB more if there is italic.

## Usage

```css
code {
  font-family: "Darkmatter Mono", monospace;
}
```

Browsers and macOS pick the optical size from the font size. Apps without optical sizes show the 14 px cut. The width of the cell in em depends on the optical size and the width setting, never on the weight.

Most of Inter's stylistic sets and character variants are there, such as `ss01` for open digits and `cv11` for a single-storey `a`. The slashed `0`, the tailed `l`, the `I` with serifs and the round commas are the only forms. Ligatures, kerning and Inter's own contextual alternates are left out, because they would break the grid.

In VS Code, set the weight with `editor.fontWeight`. A `wght` in `editor.fontVariations` applies to bold text too, which then looks no bolder than the rest.

### Width

The width axis (`wdth`) is given in percent of the normal cell:

| `wdth` | Cell up to 14 px | Cell at 32 px |
| --- | --- | --- |
| 75 | 0.45 em | 0.41 em |
| 100 | 0.60 em | 0.55 em |
| 125 | 0.75 em | 0.69 em |

- CSS: `font-stretch: 90%`.
- VS Code: `"editor.fontVariations": "'wdth' 90"`.
- Ghostty: `font-variation = wdth=90`, and the same for `font-variation-bold`, `font-variation-italic` and `font-variation-bold-italic`.

The named styles are the nine weights at normal width, so an app that offers nothing but named styles stays at 100.

### Wide letters next to narrow ones

`m` and `w` have to squeeze into the cell, while `i` and `l` leave room in theirs. Side by side, the wide letter takes some of that room: in `film`, the `m` is drawn wider and the `l` moves over. Every cell keeps its width, so nothing after it moves. The idea comes from Monaspace, which calls it texture healing. The OpenType feature is `calt`.

`m w M W æ œ % @` take room from `i j l r t f I`, from punctuation such as `. , : '` and from the space between two words. Accented, Greek and Cyrillic letters do the same. Digits and punctuation stay put, and a word after an indent, a bullet or `//` starts where it always did, so rows line up.

- Browsers and most macOS apps do this by themselves. In CSS, `font-variant-ligatures: no-contextual` turns it off.
- VS Code: `"editor.fontLigatures": true` turns it on.
- Ghostty: `font-feature = -calt` turns it off. At the cursor, letters go back to their normal form; `font-shaping-break = no-cursor` stops that.

### Build

```sh
./build.py
```

This needs [uv](https://docs.astral.sh/uv/), which `nix develop` provides. It reads `sources/` and writes `fonts/` in about half a minute. The same sources give the same files, and CI checks that `fonts/` is up to date.

Two things in `fonts/web/` are for a page about the font:

- `metadata.json` has its names, axes and measures.
- `glyphs/` shows every glyph, also the hundreds that no character leads to. With its stylesheet, glyph *n* is the character `U+F0000` plus *n* in the family `Darkmatter Mono Glyphs`. `regular.json` and `italic.json` have the name and the characters of each glyph, in the same order.

## Contributing

The cell and the proportions of letters are constants at the top of `fitter.py`, those of signs at the top of `signs.py`. `arches.py` draws the arms of `f` and `r`, and `healing.py` has the rules for neighbouring letters. After a change, rebuild `fonts/` and look at real code next to Source Code Pro and PT Mono, at 12 px and large.

The font's name is `FAMILY` in `build.py`. It must not contain "Inter", which is a trademark of Rasmus Andersson.

## License

[SIL Open Font License 1.1](OFL.txt). Derived from [Inter](https://github.com/rsms/inter) 4.001 by Rasmus Andersson. Box drawing, block elements and a few signs (`⌁ ☎ ♩ ♬`), which Inter lacks, come from Inter Mono 1.611 by The Inter Mono Project Authors. Not affiliated with either.
