# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The auth providers: one module per identity source behind the same
resolve contract.  ``oidc`` is the real one (Cloudflare Zero Trust and
any standard provider); ``anonymous`` lives in ``service`` itself (the
default mode binds the shared public account).
"""
