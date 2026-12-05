# O3 responsive-layout release acceptance

## Purpose

This is the canonical browser matrix for the HIS-0018 shared O3 compact-layout
correction. It replaces the executable copy formerly described only inside the
implementation sub-scope. Direct system Chrome is authoritative because the
matrix depends on rendered width, visible controls and real interaction.

Start every row through the canonical W1 portal and Keycloak path with a fresh
profile and real `sekmet-50` login. At each width require both
`document.documentElement.scrollWidth <= document.documentElement.clientWidth`
and `#omrs-apps-container.scrollWidth <= #omrs-apps-container.clientWidth`.
A visible table may scroll inside its own bounded container; content or actions
must not be hidden or clipped to manufacture a passing measurement.

| ID | Viewport and surface | Required result |
|---|---|---|
| O3R-01 | 411x810, English O3 home | Header, navigation and dashboard render with no root overflow, failed request, page error or inaccessible action. |
| O3R-02 | 411x810, English patient search with results | The compact result interaction is usable; search, selection and result details do not create root overflow. |
| O3R-03 | 411x810, selected patient's default chart | Dashboard cards, patient header and primary actions remain readable and operable without hidden controls. |
| O3R-04 | 411x810, one opened but unsubmitted clinical workspace | Form content, validation affordances, save/cancel controls and workspace close remain visible and usable; no business record is submitted. |
| O3R-05 | 411x810, representative bounded table | Any horizontal scrolling remains local to the visible table container and does not move the O3 document or application root. |
| O3R-06 | 411x810, Arabic variants of surfaces that supply Arabic | Native Arabic content, RTL direction, navigation and actions render without raw message codes, clipping or root overflow. |
| O3R-07 | 768x1024 tablet regression | Existing tablet layout selection, navigation and representative workflow behavior remain unchanged. |
| O3R-08 | 1440x900 desktop regression | Existing desktop layout selection, navigation and representative workflow behavior remain unchanged. |

Record the first overflowing element, owning MFE and route for any failed row.
Do not fix a failure with global overflow hiding or an unbounded consumer-MFE
campaign; return the exact residual owner for a bounded decision.
