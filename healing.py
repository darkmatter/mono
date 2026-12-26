"""Choose the forms of wide and narrow letters that stand side by side.

A cell is tight for m and w and leaves i and l room to spare. Where they meet,
the wide letter is drawn wider, into the cell of the narrow one, which makes
way. Every advance stays the same. Monaspace calls this texture healing.

The fitter draws the forms and names them after the edges of the cell that
moved: .left, .right and .both.
"""

import unicodedata
from bisect import bisect

import fontTools.merge.layout  # noqa: F401 - adds mapLookups to the layout tables
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont

# Punctuation with room to spare for a wide letter beside it. It stays where it
# is, so that it lines up from one row to the next.
ROOMY = ".,:;'`!|·‘’‚‛"
RULES = """
@before = [@narrow @roomy];
@after = [@narrow @roomy @space];
@reach_left = [@wide_left @wide_both];
@reach_right = [@wide_right @wide_both];
feature calt {
  lookup take {
    lookupflag IgnoreMarks;
    # Two of them side by side, as in "mm", take room together or not at all.
    sub @before @wide' @after by @wide_both;
    sub @before @wide' @wide @after by @wide_left;
    ignore sub @before @wide' @wide;
    sub @before @wide' by @wide_left;
    # A space lends room between words. Elsewhere it often leads up to a column,
    # as in lists and comments, and there the rows should line up.
    sub @word @space @wide' @after by @wide_both;
    sub @word @space @wide' @wide @after by @wide_left;
    ignore sub @word @space @wide' @wide;
    sub @word @space @wide' by @wide_left;
    ignore sub @wide @wide' @after;
    sub @wide' @after by @wide_right;
  } take;
  lookup lend {
    lookupflag IgnoreMarks;
    sub @reach_right @narrow' @reach_left by @narrow_both;
    sub @reach_right @narrow' by @narrow_left;
    sub @narrow' @reach_left by @narrow_right;
  } lend;
} calt;
"""


def add_healing(font, fitter):
    """Let wide letters take room from what is beside them."""
    classes = {}
    for name, forms in fitter.forms.items():
        for form in forms if fitter.groups[name] else ():
            members = classes.setdefault(fitter.groups[name] + form.replace(".", "_"), [])
            members.append(fitter.swap.get(name, name) + form)
    cmap, order = font.getBestCmap(), font.getGlyphOrder()
    kinds = {name: unicodedata.category(chr(cp)) for cp, name in cmap.items()}
    signs = {cmap[ord(c)] for c in ROOMY}
    classes["roomy"] = [name for name in order if name.partition(".")[0] in signs]
    classes["space"] = [name for name in order if kinds.get(name) == "Zs"]
    # A space lends room once: not if the letter before it has taken it.
    taken = {*classes["wide_right"], *classes["wide_both"]}
    classes["word"] = [
        name for name in order
        if kinds.get(name.partition(".")[0], "")[:1] in ("L", "N") and name not in taken]
    code = [f"@{name} = [{' '.join(members)}];" for name, members in classes.items()]
    add_feature(font, "\n".join(code) + RULES)


def add_feature(font, code):
    """Add a feature, given in feature code, after all other substitutions."""
    draft = TTFont()
    draft.setGlyphOrder(font.getGlyphOrder())
    addOpenTypeFeaturesFromString(draft, code)
    new, table = draft["GSUB"].table, font["GSUB"].table
    lookups, records = table.LookupList.Lookup, table.FeatureList.FeatureRecord
    moved = {i: i + len(lookups) for i in range(len(new.LookupList.Lookup))}
    new.LookupList.mapLookups(moved)
    new.FeatureList.mapLookups(moved)
    lookups += new.LookupList.Lookup
    record, = new.FeatureList.FeatureRecord
    at = bisect([r.FeatureTag for r in records], record.FeatureTag)
    records.insert(at, record)
    for script in table.ScriptList.ScriptRecord:
        languages = [r.LangSys for r in script.Script.LangSysRecord]
        for system in filter(None, [script.Script.DefaultLangSys, *languages]):
            system.FeatureIndex = sorted([at, *(i + (i >= at) for i in system.FeatureIndex)])
