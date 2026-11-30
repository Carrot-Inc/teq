"""Source ranges and entry points of the Scala 3.8.4 adaptation traversal."""

RUST_FUNCTIONS = {
    "src/interp/quoted.rs": "member_type_of",
    "src/typer/anon.rs": "class_bound class_bound_avoiding avoid_refinement avoid_missing avoid_missing_form",
    "src/typer/apply.rs": (
        "seen_from_parts seen_from_prefix sig_seen_from sig_seen_as member_seen_from "
        "sig_seen_from_outer seen_from_enclosing_this seen_from_enclosing_this_of "
        "seen_from_outer_steps prefix_stand_in external_opaque_result captured_lower_bound "
        "companion_apply_sig lexical_extension_prefix"
    ),
    "src/typer/conversions.rs": "shape_seen_from wild_approx_vars wild_approx_vars_form",
    "src/typer/depfun.rs": "*",
    "src/typer/deps.rs": "info_seen_from subst_from",
    "src/typer/derive.rs": "case_type",
    "src/typer/exports.rs": "trait_member_subst trait_member_receiver",
    "src/typer/expr.rs": "val_of_object local_object_sub result_leaks result_parts escapes_block",
    "src/typer/import_check.rs": (
        "path_stable info_stable is_stable_member is_stable_type compiletime_applied "
        "path_realizability prefix_realizability term_realizability realizability_of"
    ),
    "src/typer/inline.rs": "avoid_bindings subst_inline_tparams seen_from_receiver_paths",
    "src/typer/loader/declared.rs": "pickled_signature_seen",
    "src/typer/loader/mod.rs": "loaded_ctor_types_seen_from",
    "src/typer/loader/occurrences.rs": "member_result_type seen_from_receiver",
    "src/typer/loader/types.rs": "map_type_ref seen_from_inner_object_path path_singleton",
    "src/typer/members.rs": (
        "as_seen_from own_seen_from rebase rebase_retaining rebase_form outer_seen_from outer_subst "
        "encloses enclosing_this to_prefix stable_root path_underlying widen_path member_bounds "
        "member_upper opened_member opened_rec fix_members_through fix_members_through_form "
        "derived_match_alias seen_from_outer_path opaque_seen_from derived_opaque unresolved_member "
        "prefix_of projection_prefix path_of member_path path_of_ref subst_paths "
        "subst_paths_keeping approx_paths class_param_projection refinement_sig rebind_tparams "
        "self_type_derives specialised_alias specialise_aliases rebase_in member_sig_seen_from "
        "sig_in_subclass approx_member object_member_path widen_type refinement_matches"
    ),
    "src/typer/overload.rs": "seen_from_enclosing_outer owner_seen_from_enclosing",
    "src/typer/pat.rs": "widen_if_unstable widened_path",
    "src/typer/resolve.rs": "singleton_type type_path given_singleton is_stable_path_member check_self_types",
    "src/typer/substitution.rs": "seen_from_walked_receiver",
    "src/typer/subtype.rs": (
        "seen_from_whole prefix_base_type met_instances seen_from_instance denot_info "
        "member_info_on owner_subst renamed_info renamed_bounds declared_singleton subst_approx "
        "subst_approx_form avoid_params avoid_params_form avoid_params_of avoid_range "
        "derived_annotated range_at range_end written_range derived_applied_alias nothing_and "
        "merged_lub check_hygienic eta_expand"
    ),
    "src/typer/value_exports.rs": "forwarded_type forwarded_lambda_bounds",
    "src/types.rs": (
        "subst subst_in subst_retaining subst_form subst_list subst_list_in subst_rec_this "
        "subst_rec_this_form subst_refinement map_parts map_retention"
    ),
}

SCALA_RANGES = [
    ("core/TypeOps.scala", 35, 125),
    ("core/TypeOps.scala", 127, 131),
    ("core/Types.scala", 6197, 6237),
    ("core/Types.scala", 6280, 6564),
    ("core/Types.scala", 6565, 6576),
    ("core/Types.scala", 6590, 6908),
    ("core/Types.scala", 6918, 6927),
    ("core/Types.scala", 6931, 7054),
    ("core/TypeOps.scala", 424, 460),
    ("core/TypeOps.scala", 462, 545),
    ("core/TypeOps.scala", 566, 590),
    ("core/Types.scala", 4198, 4229),
    ("core/Substituters.scala", 12, 26),
    ("core/Substituters.scala", 57, 75),
    ("core/Substituters.scala", 108, 135),
    ("core/Substituters.scala", 150, 184),
    ("core/Substituters.scala", 222, 225),
    ("core/Substituters.scala", 231, 245),
    ("core/Substituters.scala", 248, 270),
]

SCALA_ENTRIES = {
    "ast/tpd.scala": [
        (525, "singleton"),
    ],
    "cc/CaptureOps.scala": [
        (205, "derivedCapturingType"),
    ],
    "core/Annotations.scala": [
        (63, "mapWith"),
        (85, "refersToParamOf"),
    ],
    "core/CheckRealizable.scala": [
        (46, "realizability"),
        (76, "realizability"),
    ],
    "core/Denotations.scala": [
        (134, "asSeenFrom"),
        (1092, "computeAsSeenFrom"),
        (1105, "derived"),
        (1107, "needsPrefix"),
        (1123, "hasOriginalInfo"),
        (1127, "ownerIsPrefix"),
        (1146, "normalizedArgBounds"),
        (1153, "hasBoundsDependingOnParamsOf"),
        (1155, "apply"),
    ],
    "core/SymDenotations.scala": [
        (63, "owner"),
        (66, "flags"),
        (710, "seesOpaques"),
        (803, "isStableMember"),
        (804, "isUnstableValue"),
        (870, "derivesFrom"),
        (985, "membersNeedAsSeenFrom"),
        (986, "preIsThis"),
    ],
    "core/TypeApplications.scala": [
        (170, "typeParams"),
        (243, "isLambdaSub"),
        (319, "etaExpand"),
        (374, "appliedTo"),
        (443, "appliedTo"),
        (444, "appliedTo"),
        (446, "applyIfParameterized"),
    ],
    "core/TypeComparer.scala": [
        (2525, "glb"),
        (2572, "lub"),
        (2754, "andType"),
        (2771, "orType"),
        (3537, "instanceType"),
    ],
    "core/TypeErrors.scala": [
        (139, "apply"),
    ],
    "core/TypeOps.scala": [
        (422, "classBound"),
    ],
    "core/Types.scala": [
        (175, "isStable"),
        (246, "isExactlyNothing"),
        (331, "isArgPrefixOf"),
        (548, "isMatchAlias"),
        (786, "member"),
        (798, "memberBasedOnFlags"),
        (821, "findMember"),
        (1183, "memberInfo"),
        (1189, "asSeenFrom"),
        (1204, "frozen_<:<"),
        (1289, "baseType"),
        (1341, "stripTypeVar"),
        (1345, "stripAnnots"),
        (1346, "stripAnnots"),
        (1355, "rewrapAnnots"),
        (1380, "widen"),
        (1397, "widenSingleton"),
        (1408, "widenTermRefExpr"),
        (1418, "widenExpr"),
        (1424, "widenIfUnstable"),
        (1748, "lookupRefined"),
        (1749, "loop"),
        (1781, "select"),
        (1785, "select"),
        (1789, "select"),
        (1792, "select"),
        (1795, "select"),
        (1806, "normalizedPrefix"),
        (1913, "bounds"),
        (1925, "loBound"),
        (1931, "hiBound"),
        (2004, "substParams"),
        (2311, "fold"),
        (2312, "map"),
        (2416, "symbol"),
        (2446, "currentSymbol"),
        (2455, "currentValidSymbol"),
        (2463, "stableInRunSymbol"),
        (2467, "info"),
        (2543, "disambiguate"),
        (2549, "disambiguate"),
        (2561, "memberDenot"),
        (2574, "memberDenot"),
        (2685, "infoDependsOnPrefix"),
        (2741, "reduceProjection"),
        (2782, "argForParam"),
        (2831, "derivedSelect"),
        (2904, "withPrefix"),
        (2905, "reload"),
        (3181, "derivedSuperType"),
        (3289, "newLikeThis"),
        (3292, "derivedRefinedType"),
        (3390, "derivedRecType"),
        (3394, "rebind"),
        (3398, "isReferredToBy"),
        (3446, "apply"),
        (3448, "normalize"),
        (3464, "closeOver"),
        (3483, "derivedFlexibleType"),
        (3530, "derivedAndOrType"),
        (3562, "derivedAndType"),
        (3566, "derived_&"),
        (3715, "derivedOrType"),
        (3789, "apply"),
        (3820, "derivedExprType"),
        (3954, "derivedLambdaType"),
        (3960, "newLikeThis"),
        (3961, "substParams"),
        (4719, "cachedIsStable"),
        (4736, "computeIsStable"),
        (4804, "isUnreducibleWild"),
        (4831, "tyconTypeParams"),
        (4836, "hasWildcardArg"),
        (4838, "derivedAppliedType"),
        (4990, "derivedSkolemType"),
        (5019, "derivedSkolemType"),
        (5191, "stripTypeVar"),
        (5242, "derivedMatchType"),
        (5633, "derivedClassInfo"),
        (5637, "derivedClassInfo"),
        (5733, "derivedTypeBounds"),
        (5750, "&"),
        (5771, "|"),
        (5776, "&"),
        (5781, "|"),
        (5809, "derivedAlias"),
        (5844, "apply"),
        (5846, "empty"),
        (5866, "apply"),
        (5887, "derivedAnnotatedType"),
        (5892, "stripTypeVar"),
        (5895, "stripAnnots"),
        (5942, "derivedJavaArrayType"),
        (6011, "effectiveBounds"),
        (6015, "derivedWildcardType"),
        (6049, "sameKindAs"),
    ],
    "inlines/Inliner.scala": [
        (177, "unapply"),
    ],
}

# Explicit callees of the entry families outside the by-name lookup files.
EXTERNAL_ENTRIES = {
    "cc/CaptureSet.scala": [
        (408, "map"),
        (1762, "ofType"),
        (1801, "ofTypeDeeply"),
    ],
    "core/Symbols.scala": [
        (838, "newImportSymbol"),
        (842, "newImportSymbol"),
        (916, "mapSymbols"),
    ],
    "printing/Showable.scala": [
        (23, "show"),
    ],
    "reporting/trace.scala": [
        (54, "conditionally"),
        (64, "apply"),
    ],
    "util/Stats.scala": [
        (24, "record"),
    ],
}

SCALA_ARMS = [
    ("core/Types.scala", 6913, "class Range", "Range constructor"),
    ("core/Types.scala", 6613, "AndType(lo, hi)", "range: negative exact bottom"),
    ("core/Types.scala", 6610, "expandedHi.derivedLambdaType(resType = AndType(lo, expandedHi.resType))", "range: higher-kinded negative exact bottom"),
    ("core/Types.scala", 4725, "if myisStableRunId != ctx.runId then", "cachedIsStable: run stamp"),
    ("core/Types.scala", 176, "case tp: TermRef => tp.symbol.isStableMember && tp.prefix.isStable || tp.info.isStable", "TermRef: completed prefix-adapted info"),
    ("core/Types.scala", 179, "case tp: ExprType => tp.resultType.isStable", "ExprType: stability of the result"),
    ("core/Denotations.scala", 1147, "if symbol.isCompleted && !hasBoundsDependingOnParamsOf(symbol.owner) then", "normalizedArgBounds: completed parameter"),
    ("core/TypeOps.scala", 49, "if widenedAsf.approxCount == 0 then", "asSeenFrom: widened qualifier retry"),
    ("core/Types.scala", 6730, "else range(defn.NothingType, parent)", "derivedRefinedType: alias-bound fallback"),
    ("core/Types.scala", 6806, "range(defn.NothingType, defn.AnyType)", "derivedAppliedType: lambda or non-term argument fallback"),
    ("core/Types.scala", 6809, "range(defn.NothingType, tp.derivedAppliedType(tycon, args.map(rangeToBounds)))", "derivedAppliedType: wildcard application fallback"),
    ("core/Types.scala", 6860, "case Range(lo, hi) => range(bound.bounds.lo, bound.bounds.hi)", "derivedMatchType: ranged scrutinee"),
    ("core/Types.scala", 6875, "else range(defn.NothingType, info)", "derivedSkolemType: changed info"),
]
