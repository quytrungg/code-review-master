# Reports domain review

This file is the entry point for a reports change and the rule for choosing its subject files. The reports domain spans three codebases — the reports modules of the `employment-hero` main app, the `reports-service` repository, and the reports module of `frontend-core`. Read the orientation map, then `references/reports-domain/access-and-scoping.md` plus each subject file the changed code touches — and nothing else. Each bullet in a subject file is one rule; where a rule conflicts with the code under review, the code wins.

## Orientation

Read this map before the rules, because most report defects are a value or a check that is correct in one of these layers and missing in the next.

- **Main app owns definitions and permissions.** `DashboardReport` is built from `ReportWidget` and `ReportWidgetFilter` rows. `Reports::GenerateDashboardReports.generate` syncs those rows from the declarative registry in `app/lib/reports/reports_registration/*.rb`. Build-your-own reports (BYOR, also called custom reports) are `CustomReport` behind a `DashboardReport`, with `CustomReportShare` rows for sharing, `CustomReports::Query::*` field modules, and `CustomReportFileWorker` for exports; the `Custom reports (BYOR)` section carries their rules for every layer. A `StandardReport` is a global template published to organisations through its `mode` and `standard_report_organisations`. Report access is decided in `DashboardReports::GetReportAccessibilities`, member scope comes from `PeopleReport::GetReportingMembersService` and the `MembersFinder::*Reportable` finders, widget data comes from `ReportWidgets::Fetcher` and `report_widgets/data_builders/<report>/*`, and CSV exports run through `Csv::V2` and `ReportWidgetFileWorker`.
- **Reports-service holds a reporting copy.** Source services publish to `<Source>.ReportsData.<Entity>` topics after commit, with best-effort delivery: consumers catch, report and move on, and there is no retry or dead-letter queue. Missed rows are repaired by the pull-based backfill (`Reports.BackfillRequest` / `Reports.BackfillResponse`), which replays rows as updates but never replays deletes. Rows land in sync tables, then in `dim_*`, `fact_*` and `snapshot_*` tables declared by the YAML catalog in `config/catalog/`. Query modules (`Query::<Module>`, `has_field`) define the report fields. The V1 engine (`Query::PreviewBuilder`, `Query::ExportBuilder`) and the V2 engine (`Query::ReportBuilder::BaseBuilder`, `Query::ModuleRegistry`, grain strategies) share no state. Permission keys and visible members come from the main app over gRPC.
- **Two permission paths, not one.** The ad-hoc `ExecuteQuery` RPC applies the catalog allow-list, `FieldAccessPolicy` and `FieldPermissionChecker`. A saved custom report's search, view and CSV go `report_widgets/:id/search|csv` → `ReportWidgets::GetData` → `CustomReports::Search` → `PermittedFieldsResolver`, and none of the `ExecuteQuery` checks run on that chain. `Query::ModulePermissionKeys::BY_MODULE` narrows rows on it; it does not gate fields.
- **Frontend.** `apps/hr-web-app/src/modules/reports` holds the report list (`reportList/`), the details page and widget shell (`Details/WidgetBlock.tsx`, `WidgetFilters/index.v2.tsx`), the predefined tables (`genericWidgets/ReportTable/DefaultReportTable.tsx`, `predefinedTable/<domain>/*`), and the BYOR canvas (`ReportCanvas/`). `apiCalls/` mixes Redux `useApi` calls to `dashboard_reports/*` with react-query calls to the reports-service `/preview` and `/search` endpoints. `modules/customReport` is only the legacy `/custom_reports` redirect.

## Choose from the change, not the title

Read `references/reports-domain/access-and-scoping.md` every time. It carries the field, row and tenant access rules and the report feature flags that apply whatever surface the change lives in, and it is small enough to always ride along.

| Read | When the change touches |
|------|-------------------------|
| `references/reports-domain/main-app-reports.md` | `DashboardReport`, `StandardReport`, `ReportWidget`, `report_widgets/`, `reports_registration/`, a report lifecycle transition, a widget data builder or filter, a CSV export, or a report job in the main app |
| `references/reports-domain/custom-reports-byor.md` | custom reports (BYOR): `CustomReport`, `CustomReports::*`, `custom_reports/`, `custom_report_files`, the reports-service `Query::*` modules and the V1/V2 engines, or the `ReportCanvas/` builder |
| `references/reports-domain/reports-service-data.md` | the `ReportsData` sync from source services, the `config/catalog/` YAML, reports-service storage and migrations, query execution, caching and Redis, request context, or the ingest write path |
| `references/reports-domain/frontend-reports.md` | the `frontend-core` reports module outside the canvas: the report list, widget shells, predefined tables, or the `dashboard_reports/*` calls |
| `references/reports-domain/tests.md` | a report spec, factory, or test helper, or a parity assertion between reports-service and the main-app report |

## Rules for the choice

- Cap the set at three subject files plus `access-and-scoping.md`. A change that seems to need more is usually two changes; say so rather than loading everything.
- When a bullet in one subject points at a rule that lives in another subject file, open that file before applying it; the check and the rule it points at are one contract.
- A BYOR change reads the `custom-reports-byor.md` subsection for each layer it touches and checks that the counterpart change on the other layers exists.
- Write the subject files read into the step ledger. A review that named a subject but never opened it reads the same as one that read and cleared it.
- Name the chosen subject files in the delegated brief, so a delegated pass reads the same set as the parent. Where the parent cannot decide before dispatch, hand over this file and let the pass apply the table and record its choice.
