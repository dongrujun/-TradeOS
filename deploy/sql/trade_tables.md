# TradeOS 企业库表（前缀 `trade_`）

换票后按 `Svs_MoreDataSource` 连企业独库；首次访问对该库 `create_all` + 确保 `trade_app_users`。

| 逻辑名 | 物理表 |
|--------|--------|
| customers | trade_customers |
| customer_interactions | trade_customer_interactions |
| discovery_tasks | trade_discovery_tasks |
| discovered_websites | trade_discovered_websites |
| raw_pages | trade_raw_pages |
| parsed_pages | trade_parsed_pages |
| company_profiles | trade_company_profiles |
| outreach_tasks | trade_outreach_tasks |
| email_events | trade_email_events |
| mail_accounts | trade_mail_accounts |
| erp_customer_cache | trade_erp_customer_cache |
| ai_analysis_logs | trade_ai_analysis_logs |
| tasks | trade_tasks |
| source_tasks | trade_source_tasks |
| app_users | trade_app_users |
| user_action_logs | trade_user_action_logs |

禁止改 `Sys_*` / 业务单据表。发布前可对试点企业库预跑 ORM `create_all`，运行账号若无 DDL 权限须 DBA 预建。
