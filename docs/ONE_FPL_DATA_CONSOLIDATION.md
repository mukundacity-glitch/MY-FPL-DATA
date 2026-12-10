# One FPL DATA — consolidation checkpoint

Goal: one private mathematical repository and one canonical consumer interface. The user requested consolidation and eventual retirement of separate V3 branches. The original VORTEX V3 equations are retained as evidence and baseline; deleting the original calculations would break parity.

## Source consolidation
- Existing main: 86e8e8b1e26181e82c86cf3962e0c8233df827cc
- Master source branch: 53b8bd0635dea493dcb9217da22528b2d910f762
- Dated V3 planning branch: 90b9f1f89f7995d775a4a589f3206c622c8be18f
- Shared merge ancestor: cd7aac8480538a2c007d7ac6f547f2d9e95512a3
- Existing main-only design system, consumer reader, archive updates, and workflow behavior are preserved. README is resolved in favor of the main documentation with local model links. Three branch-specific verification workflows are not activated in this change.
- Original source models, benchmarks, historical evidence and the December 8 V3 planning archives are now together in this proposed tree. The latter are explicitly frozen, not fresh predictions.

## Outstanding
- The remaining-season research kernel is not selected V3. No averaging, silent model substitution, promotion or timestamp changes. A single active live forecast path still requires a verified fresh V3 calculation interface with restored inputs and parity tests.
- Existing pinned consumers and master refresh workflow still refer to the old branches. Keep those references until migrated and verified; premature deletion would break readers and scheduled exports. Do not change other repositories in this consolidation.
- The current master and consumer production flags remain unchanged. No rendering, publishing or scheduled workflow changes are included.
- Test the consolidated tree before merge. Only retire redundant branches after verified replacements and dependency inventory.
