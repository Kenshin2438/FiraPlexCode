"""Transplant FiraCode's contextual ligatures into the matching Plex Mono italic."""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables


def graft_ligatures(target: TTFont, donor_path: Path) -> tuple[int, int]:
    """Graft FiraCode's contextual alternates (calt) into the target in place.

    Both fonts must use the same units per em: glyphs and advances are copied
    without scaling. Return the counts of added glyphs and lookups, in that order.
    """
    with TTFont(donor_path) as donor:
        donor_gsub = donor["GSUB"].table
        donor_lookups = donor_gsub.LookupList.Lookup
        calt_lookup_indices = {
            lookup_index
            for record in donor_gsub.FeatureList.FeatureRecord
            if record.FeatureTag == "calt"
            for lookup_index in record.Feature.LookupListIndex
        }
        lookup_indices = _donor_lookup_closure(donor_lookups, calt_lookup_indices)
        copied_lookups = {index: copy.deepcopy(donor_lookups[index]) for index in lookup_indices}
        glyph_count = _copy_referenced_glyphs(target, donor, copied_lookups.values())

    # Coverage tables must follow the target's glyph IDs, including those just added.
    glyph_ids = target.getReverseGlyphMap(rebuild=True)
    target_gsub = target["GSUB"].table
    lookup_index_map = _append_lookups(target_gsub.LookupList, copied_lookups, glyph_ids)
    # Register only the original entry points. Nested lookups need their calling context.
    _register_calt_feature(
        target_gsub, [lookup_index_map[index] for index in sorted(calt_lookup_indices)]
    )
    return glyph_count, len(copied_lookups)


def _donor_lookup_closure(
    lookups: list[otTables.Lookup], calt_lookup_indices: set[int]
) -> list[int]:
    pending = list(calt_lookup_indices)
    closure = set()
    while pending:
        index = pending.pop()
        if index in closure:
            continue
        closure.add(index)
        pending.extend(record.LookupListIndex for record in _subst_lookup_records(lookups[index]))

    # Traversal order can differ from the order in which the donor applies lookups.
    return sorted(closure)


def _copy_referenced_glyphs(
    target: TTFont, donor: TTFont, lookups: Iterable[otTables.Lookup]
) -> int:
    donor_glyph_order = donor.getGlyphOrder()
    donor_only_glyphs = set(donor_glyph_order).difference(target.getGlyphOrder())
    glyphs_to_copy = {
        value
        for lookup in lookups
        for value in _lookup_values(lookup)
        if isinstance(value, str) and value in donor_only_glyphs
    }

    # Shared glyphs keep their Plex outlines. Add the rest in donor order for stable IDs.
    target_glyf, donor_glyf = target["glyf"], donor["glyf"]
    target_hmtx, donor_hmtx = target["hmtx"], donor["hmtx"]
    for glyph_name in donor_glyph_order:
        if glyph_name in glyphs_to_copy:
            target_glyf[glyph_name] = copy.deepcopy(donor_glyf[glyph_name])
            target_hmtx[glyph_name] = donor_hmtx[glyph_name]
    return len(glyphs_to_copy)


def _append_lookups(
    lookup_list: otTables.LookupList,
    copied_lookups: dict[int, otTables.Lookup],
    glyph_ids: dict[str, int],
) -> dict[int, int]:
    # Appending leaves Plex's indices intact. Only references inside the copies need remapping.
    lookup_index_map = {
        donor_index: target_index
        for target_index, donor_index in enumerate(copied_lookups, start=len(lookup_list.Lookup))
    }
    for lookup in copied_lookups.values():
        _sort_coverages(lookup, glyph_ids.__getitem__)
        for record in _subst_lookup_records(lookup):
            record.LookupListIndex = lookup_index_map[record.LookupListIndex]

    lookup_list.Lookup.extend(copied_lookups.values())
    lookup_list.LookupCount = len(lookup_list.Lookup)
    return lookup_index_map


def _register_calt_feature(gsub: otTables.GSUB, lookup_indices: list[int]) -> None:
    feature = otTables.Feature()
    feature.FeatureParams = None
    feature.LookupListIndex = lookup_indices
    feature.LookupCount = len(lookup_indices)
    record = otTables.FeatureRecord()
    record.FeatureTag = "calt"
    record.Feature = feature

    feature_list = gsub.FeatureList
    feature_index = len(feature_list.FeatureRecord)
    feature_list.FeatureRecord.append(record)
    feature_list.FeatureCount = len(feature_list.FeatureRecord)
    for script_record in gsub.ScriptList.ScriptRecord:
        script = script_record.Script
        lang_systems = [script.DefaultLangSys]
        lang_systems.extend(lang_record.LangSys for lang_record in script.LangSysRecord)
        for lang_sys in lang_systems:
            if lang_sys is not None:
                lang_sys.FeatureIndex.append(feature_index)
                lang_sys.FeatureCount = len(lang_sys.FeatureIndex)


def _subst_lookup_records(lookup: otTables.Lookup) -> Iterator[otTables.SubstLookupRecord]:
    for value in _lookup_values(lookup):
        if isinstance(value, otTables.SubstLookupRecord):
            yield value


def _lookup_values(lookup: otTables.Lookup) -> Iterator[object]:
    # Glyph names can occur in mapping keys as well as rule/coverage values.
    pending = [lookup]
    seen = set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, dict):
            pending.extend(node)
            pending.extend(node.values())
        elif isinstance(node, (list, tuple)):
            pending.extend(node)
        else:
            yield node
            if hasattr(node, "__dict__"):
                pending.extend(vars(node).values())


def _sort_coverages(lookup: otTables.Lookup, glyph_id: Callable[[str], int]) -> None:
    # Single and multiple substitutions compile their maps in target glyph order.
    if lookup.LookupType in (1, 2):
        return
    if lookup.LookupType != 6:
        raise ValueError(f"Unexpected FiraCode calt lookup type: {lookup.LookupType}")
    for subtable in lookup.SubTable:
        if subtable.Format == 1:
            # Coverage and rule sets share an index. Sorting glyphs alone changes the rules.
            pairs = sorted(
                zip(subtable.Coverage.glyphs, subtable.ChainSubRuleSet, strict=True),
                key=lambda pair: glyph_id(pair[0]),
            )
            subtable.Coverage.glyphs = [glyph for glyph, _ in pairs]
            subtable.ChainSubRuleSet = [rules for _, rules in pairs]
        elif subtable.Format == 2:
            subtable.Coverage.glyphs.sort(key=glyph_id)
        elif subtable.Format == 3:
            for coverage in (
                *subtable.BacktrackCoverage,
                *subtable.InputCoverage,
                *subtable.LookAheadCoverage,
            ):
                coverage.glyphs.sort(key=glyph_id)
        else:
            raise ValueError(f"Unexpected chained substitution format: {subtable.Format}")
