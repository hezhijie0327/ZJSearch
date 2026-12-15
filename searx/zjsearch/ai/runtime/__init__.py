# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The AI stack's run runtime: the host registry, the journal shadow and
the shared run profile (modes, budgets, capability gates).  These
modules host and bound a run; they never know the task above them.
"""