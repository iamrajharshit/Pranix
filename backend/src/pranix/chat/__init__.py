# SPDX-License-Identifier: AGPL-3.0-only
"""VEDA chat (V1, FR-CHAT, AI routing design §4): crisis check, scope, masking, router, context, guard.

The model never computes and never fetches: the server decides which chart facts VEDA sees, masks
personal details in what the person typed, checks every sentence before it is sent, and falls back to
prepared answers built from the same facts when no provider answers. Nothing typed is stored or logged.
"""
