# Preserve v1 evidence beside the M1 economic rules

The October 10 M1 implementation adds food, configurable trade terms and
resource-based measurements while retaining one episode controller and an
explicit legacy path. M1 uses immutable resource maps, trace/configuration
version 2 and observation version 3; recorded v1 data keeps its energy-only
state, action identifiers, payoffs, prompt settings and metrics. Version dispatch
at configuration, validation and presentation boundaries costs some parallel
format handling, but avoids destructive migration or silently changing the
meaning of research evidence; the public application defaults to M1 while the
legacy controller default remains compatible with existing callers.
