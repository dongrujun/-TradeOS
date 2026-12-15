-- HX TradeOS · SQL Server 版数据库结构
-- 由 database/schema.sql（MySQL）机械转换，表名/字段名/索引名/外键名保持一致。
-- 目标: SQL Server 2019+，排序规则 Chinese_PRC_CI_AS（中文内容用 NVARCHAR 存储）。
-- 与 MySQL 版的差异，仅这几处，均为方言必需：
--   1. json / longtext / text -> NVARCHAR(MAX)；varchar -> NVARCHAR
--   2. datetime -> DATETIME2(0)；AUTO_INCREMENT -> IDENTITY(1,1)
--   3. ON UPDATE CURRENT_TIMESTAMP 改为 AFTER UPDATE 触发器（见文件末尾）
--   4. 外键建表后统一 ALTER 添加

SET NOCOUNT ON;
GO

IF DB_ID(N'tradeos') IS NULL
    CREATE DATABASE tradeos COLLATE Chinese_PRC_CI_AS;
GO
USE tradeos;
GO

IF OBJECT_ID(N'dbo.ai_analysis_logs', N'U') IS NULL
CREATE TABLE [ai_analysis_logs] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [company_profile_id] BIGINT NOT NULL,
  [analysis_type] NVARCHAR(50) NOT NULL,
  [prompt_version] NVARCHAR(50) NULL,
  [input_hash] NVARCHAR(64) NULL,
  [result_json] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_ai_analysis_logs] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.app_users', N'U') IS NULL
CREATE TABLE [app_users] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [username] NVARCHAR(100) NOT NULL,
  [display_name] NVARCHAR(100) NOT NULL,
  [password_hash] NVARCHAR(255) NOT NULL DEFAULT '',
  [role] NVARCHAR(50) NOT NULL DEFAULT 'sales',
  [status] NVARCHAR(50) NOT NULL DEFAULT 'active',
  [phone] NVARCHAR(50) NULL,
  [email] NVARCHAR(255) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_app_users] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.company_intelligence_reports', N'U') IS NULL
CREATE TABLE [company_intelligence_reports] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [task_id] BIGINT NULL,
  [discovered_website_id] BIGINT NULL,
  [customer_id] BIGINT NULL,
  [company_profile_id] BIGINT NULL,
  [company_name] NVARCHAR(255) NULL,
  [domain] NVARCHAR(255) NULL,
  [candidate_url] NVARCHAR(MAX) NULL,
  [website] NVARCHAR(MAX) NULL,
  [source_engine] NVARCHAR(80) NULL,
  [site_type] NVARCHAR(80) NULL,
  [is_official_site] TINYINT NULL DEFAULT '0',
  [report_status] NVARCHAR(50) NULL DEFAULT 'pending',
  [error_message] NVARCHAR(MAX) NULL,
  [intelligence_score] INT NULL DEFAULT '0',
  [lead_level] NVARCHAR(50) NULL,
  [website_score] INT NULL DEFAULT '0',
  [sem_score] INT NULL DEFAULT '0',
  [customs_score] INT NULL DEFAULT '0',
  [entity_score] INT NULL DEFAULT '0',
  [ads_strength] NVARCHAR(80) NULL,
  [google_ads_found] TINYINT NULL DEFAULT '0',
  [google_ads_count] INT NULL DEFAULT '0',
  [google_ads_verified_count] INT NULL DEFAULT '0',
  [google_ads_advertiser_count] INT NULL DEFAULT '0',
  [google_ads_first_shown] NVARCHAR(80) NULL,
  [google_ads_last_shown] NVARCHAR(80) NULL,
  [google_ads_advertisers] NVARCHAR(MAX) NULL,
  [google_ads_creatives] NVARCHAR(MAX) NULL,
  [website_summary] NVARCHAR(MAX) NULL,
  [sem_summary] NVARCHAR(MAX) NULL,
  [customs_summary] NVARCHAR(MAX) NULL,
  [entity_summary] NVARCHAR(MAX) NULL,
  [sales_angle] NVARCHAR(MAX) NULL,
  [pain_points] NVARCHAR(MAX) NULL,
  [next_action] NVARCHAR(MAX) NULL,
  [website_info_json] NVARCHAR(MAX) NULL,
  [sem_info_json] NVARCHAR(MAX) NULL,
  [business_listing_json] NVARCHAR(MAX) NULL,
  [customs_info_json] NVARCHAR(MAX) NULL,
  [raw_json] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_company_intelligence_reports] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.company_profiles', N'U') IS NULL
CREATE TABLE [company_profiles] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [company_name] NVARCHAR(255) NULL,
  [company_name_raw] NVARCHAR(500) NULL,
  [company_name_normalized] NVARCHAR(500) NULL,
  [customs_query_name] NVARCHAR(500) NULL,
  [company_name_confidence] INT NULL DEFAULT '0',
  [company_name_source] NVARCHAR(50) NULL,
  [company_name_guard_status] NVARCHAR(80) NULL,
  [company_name_guard_notes] NVARCHAR(MAX) NULL,
  [company_name_needs_cleanup] TINYINT NOT NULL DEFAULT '0',
  [domain] NVARCHAR(255) NOT NULL,
  [root_domain] NVARCHAR(255) NULL,
  [official_site_url] NVARCHAR(MAX) NULL,
  [source_page_url] NVARCHAR(MAX) NULL,
  [source_page_type] NVARCHAR(50) NULL,
  [website_guard_status] NVARCHAR(80) NULL,
  [is_official_site] TINYINT NULL DEFAULT '1',
  [alibaba_url] NVARCHAR(MAX) NULL,
  [country] NVARCHAR(100) NULL,
  [city] NVARCHAR(100) NULL,
  [province] NVARCHAR(100) NULL,
  [address_line] NVARCHAR(255) NULL,
  [postal_code] NVARCHAR(50) NULL,
  [industry] NVARCHAR(100) NULL,
  [company_type] NVARCHAR(50) NULL,
  [company_size] NVARCHAR(100) NULL,
  [founded_year] NVARCHAR(20) NULL,
  [contact_email] NVARCHAR(255) NULL,
  [contact_phone] NVARCHAR(100) NULL,
  [contacts] NVARCHAR(MAX) NULL,
  [phones] NVARCHAR(MAX) NULL,
  [emails] NVARCHAR(MAX) NULL,
  [contact_name] NVARCHAR(255) NULL,
  [contact_role] NVARCHAR(255) NULL,
  [contact_department] NVARCHAR(255) NULL,
  [whatsapp] NVARCHAR(100) NULL,
  [linkedin_url] NVARCHAR(MAX) NULL,
  [about_summary] NVARCHAR(MAX) NULL,
  [ai_summary] NVARCHAR(MAX) NULL,
  [trigger_deep_scrape] TINYINT NOT NULL DEFAULT '0',
  [export_signal_score] INT NOT NULL DEFAULT '0',
  [hiring_signal_score] INT NOT NULL DEFAULT '0',
  [priority_score] INT NOT NULL DEFAULT '0',
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [main_products] NVARCHAR(MAX) NULL,
  [product_keywords] NVARCHAR(MAX) NULL,
  [main_business] NVARCHAR(MAX) NULL,
  [oem_odm_supported] NVARCHAR(20) NULL,
  [pain_points] NVARCHAR(MAX) NULL,
  CONSTRAINT [PK_company_profiles] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.customers', N'U') IS NULL
CREATE TABLE [customers] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [company_profile_id] BIGINT NULL,
  [company_name] NVARCHAR(255) NULL,
  [company_name_raw] NVARCHAR(500) NULL,
  [company_name_normalized] NVARCHAR(500) NULL,
  [customs_query_name] NVARCHAR(500) NULL,
  [company_name_confidence] INT NULL DEFAULT '0',
  [website] NVARCHAR(500) NULL,
  [domain] NVARCHAR(255) NULL,
  [root_domain] NVARCHAR(255) NULL,
  [country] NVARCHAR(100) NULL,
  [province] NVARCHAR(100) NULL,
  [city_name] NVARCHAR(100) NULL,
  [address_line] NVARCHAR(255) NULL,
  [postal_code] NVARCHAR(50) NULL,
  [industry] NVARCHAR(100) NULL,
  [company_type] NVARCHAR(255) NULL,
  [contact_name] NVARCHAR(255) NULL,
  [contact_role] NVARCHAR(255) NULL,
  [contact_department] NVARCHAR(255) NULL,
  [email] NVARCHAR(255) NULL,
  [phone] NVARCHAR(100) NULL,
  [whatsapp] NVARCHAR(100) NULL,
  [linkedin_url] NVARCHAR(500) NULL,
  [source] NVARCHAR(100) NULL,
  [source_page_url] NVARCHAR(MAX) NULL,
  [source_page_type] NVARCHAR(50) NULL,
  [website_guard_status] NVARCHAR(80) NULL,
  [is_official_site] TINYINT NULL DEFAULT '1',
  [status] NVARCHAR(50) NULL DEFAULT 'new',
  [priority] NVARCHAR(50) NULL DEFAULT 'normal',
  [tags] NVARCHAR(MAX) NULL,
  [pain_points] NVARCHAR(MAX) NULL,
  [remark] NVARCHAR(MAX) NULL,
  [last_contacted_at] DATETIME2(0) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [stage] NVARCHAR(50) NULL DEFAULT 'discovered',
  [score] INT NULL DEFAULT '0',
  [last_reply_at] DATETIME2(0) NULL,
  [unread_reply_count] INT NULL DEFAULT '0',
  [last_interaction_type] NVARCHAR(50) NULL,
  [main_products] NVARCHAR(MAX) NULL,
  [ai_summary] NVARCHAR(MAX) NULL,
  [company_name_source] NVARCHAR(255) NULL,
  [company_name_guard_status] NVARCHAR(80) NULL,
  [company_name_guard_notes] NVARCHAR(MAX) NULL,
  [company_name_needs_cleanup] TINYINT NOT NULL DEFAULT '0',
  [contacts] NVARCHAR(MAX) NULL,
  [phones] NVARCHAR(MAX) NULL,
  [emails] NVARCHAR(MAX) NULL,
  [trigger_deep_scrape] TINYINT NOT NULL DEFAULT '0',
  [owner_id] NVARCHAR(64) NULL,
  [owner_name] NVARCHAR(255) NULL,
  [assigned_at] DATETIME2(0) NULL,
  [assigned_by] NVARCHAR(255) NULL,
  [assign_status] NVARCHAR(50) NOT NULL DEFAULT 'unassigned',
  [last_action_by_user_id] BIGINT NULL,
  [last_action_by_user_name] NVARCHAR(100) NULL,
  [last_phone_result] NVARCHAR(100) NULL,
  [last_wechat_result] NVARCHAR(100) NULL,
  [transferable] TINYINT NOT NULL DEFAULT '0',
  [discovery_task_id] BIGINT NULL,
  [discovery_task_keyword] NVARCHAR(255) NULL,
  [discovery_task_user_id] BIGINT NULL,
  [discovery_task_user_name] NVARCHAR(100) NULL,
  CONSTRAINT [PK_customers] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.customer_assignment_logs', N'U') IS NULL
CREATE TABLE [customer_assignment_logs] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NOT NULL,
  [from_user_id] BIGINT NULL,
  [from_user_name] NVARCHAR(100) NULL,
  [to_user_id] BIGINT NULL,
  [to_user_name] NVARCHAR(100) NULL,
  [assigned_by_user_id] BIGINT NULL,
  [assigned_by_user_name] NVARCHAR(100) NULL,
  [assign_type] NVARCHAR(50) NOT NULL DEFAULT 'manual',
  [reason] NVARCHAR(255) NULL,
  [remark] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_customer_assignment_logs] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.customer_interactions', N'U') IS NULL
CREATE TABLE [customer_interactions] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NOT NULL,
  [interaction_type] NVARCHAR(50) NOT NULL,
  [content] NVARCHAR(MAX) NULL,
  [direction] NVARCHAR(20) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [user_id] BIGINT NULL,
  [user_name] NVARCHAR(100) NULL,
  [result] NVARCHAR(100) NULL,
  [next_follow_at] DATETIME2(0) NULL,
  [duration_seconds] INT NULL,
  [can_reassign] TINYINT NOT NULL DEFAULT '0',
  [reassigned_to_user_id] BIGINT NULL,
  [reassigned_to_user_name] NVARCHAR(100) NULL,
  [updated_at] DATETIME2(0) NULL,
  CONSTRAINT [PK_customer_interactions] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.customer_trade_runs', N'U') IS NULL
CREATE TABLE [customer_trade_runs] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NULL,
  [provider] NVARCHAR(80) NULL DEFAULT 'apify_importyeti',
  [actor_id] NVARCHAR(255) NULL,
  [apify_run_id] NVARCHAR(255) NULL,
  [dataset_id] NVARCHAR(255) NULL,
  [query_name] NVARCHAR(500) NULL,
  [status] NVARCHAR(50) NULL DEFAULT 'pending',
  [input_json] NVARCHAR(MAX) NULL,
  [result_count] INT NULL DEFAULT '0',
  [error_message] NVARCHAR(MAX) NULL,
  [started_at] DATETIME2(0) NULL,
  [finished_at] DATETIME2(0) NULL,
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_customer_trade_runs] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.customer_trade_shipments', N'U') IS NULL
CREATE TABLE [customer_trade_shipments] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NOT NULL,
  [summary_id] BIGINT NULL,
  [run_id] BIGINT NULL,
  [provider] NVARCHAR(80) NULL DEFAULT 'apify_importyeti',
  [record_type] NVARCHAR(80) NULL,
  [query_name] NVARCHAR(500) NOT NULL,
  [target_name] NVARCHAR(500) NULL,
  [target_url] NVARCHAR(800) NULL,
  [bol_number] NVARCHAR(255) NULL,
  [master_bill_of_lading] NVARCHAR(255) NULL,
  [carrier_code] NVARCHAR(80) NULL,
  [shipment_date] NVARCHAR(80) NULL,
  [arrival_date] NVARCHAR(80) NULL,
  [shipper_name] NVARCHAR(500) NULL,
  [consignee_name] NVARCHAR(500) NULL,
  [counterparty_name] NVARCHAR(500) NULL,
  [counterparty_url] NVARCHAR(800) NULL,
  [counterparty_country] NVARCHAR(120) NULL,
  [notify_party] NVARCHAR(500) NULL,
  [product_description] NVARCHAR(MAX) NULL,
  [hs_code] NVARCHAR(100) NULL,
  [quantity] NVARCHAR(100) NULL,
  [quantity_unit] NVARCHAR(80) NULL,
  [weight] NVARCHAR(100) NULL,
  [weight_kg] DECIMAL(18,3) NULL,
  [container_count] INT NULL,
  [vessel] NVARCHAR(255) NULL,
  [origin_port] NVARCHAR(255) NULL,
  [destination_port] NVARCHAR(255) NULL,
  [origin_country] NVARCHAR(120) NULL,
  [destination_country] NVARCHAR(120) NULL,
  [source_url] NVARCHAR(800) NULL,
  [raw_hash] NVARCHAR(64) NULL,
  [raw_json] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_customer_trade_shipments] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.customer_trade_summary', N'U') IS NULL
CREATE TABLE [customer_trade_summary] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NOT NULL,
  [provider] NVARCHAR(80) NULL DEFAULT 'apify_importyeti',
  [query_name] NVARCHAR(500) NOT NULL,
  [company_name] NVARCHAR(500) NULL,
  [domain] NVARCHAR(255) NULL,
  [website] NVARCHAR(500) NULL,
  [query_status] NVARCHAR(50) NULL DEFAULT 'pending',
  [shipment_count] INT NULL DEFAULT '0',
  [buyer_count] INT NULL DEFAULT '0',
  [supplier_count] INT NULL DEFAULT '0',
  [first_shipment_date] NVARCHAR(50) NULL,
  [last_shipment_date] NVARCHAR(50) NULL,
  [buyers_json] NVARCHAR(MAX) NULL,
  [suppliers_json] NVARCHAR(MAX) NULL,
  [product_descriptions_json] NVARCHAR(MAX) NULL,
  [ports_json] NVARCHAR(MAX) NULL,
  [countries_json] NVARCHAR(MAX) NULL,
  [latest_run_id] BIGINT NULL,
  [raw_json] NVARCHAR(MAX) NULL,
  [error_message] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_customer_trade_summary] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.discovered_websites', N'U') IS NULL
CREATE TABLE [discovered_websites] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [task_id] BIGINT NULL,
  [keyword] NVARCHAR(255) NOT NULL,
  [candidate_url] NVARCHAR(500) NOT NULL,
  [domain] NVARCHAR(255) NULL,
  [title] NVARCHAR(500) NULL,
  [source_engine] NVARCHAR(50) NULL,
  [is_platform] TINYINT NULL DEFAULT '0',
  [is_selected] TINYINT NULL DEFAULT '0',
  [confidence_score] INT NULL DEFAULT '0',
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [global_rank] INT NULL,
  CONSTRAINT [PK_discovered_websites] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.discovery_tasks', N'U') IS NULL
CREATE TABLE [discovery_tasks] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [keyword] NVARCHAR(255) NOT NULL,
  [country] NVARCHAR(100) NULL,
  [source_engine] NVARCHAR(50) NULL,
  [status] NVARCHAR(50) NULL DEFAULT 'pending',
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [start_index] INT NOT NULL DEFAULT '30',
  [current_step] NVARCHAR(50) NULL,
  [progress_percent] INT NOT NULL DEFAULT '0',
  [latest_message] NVARCHAR(255) NULL,
  [is_archived] TINYINT NOT NULL DEFAULT '0',
  [total_found] INT NOT NULL DEFAULT '0',
  [total_parsed] INT NOT NULL DEFAULT '0',
  [total_built] INT NOT NULL DEFAULT '0',
  [error_message] NVARCHAR(500) NULL,
  [created_by_user_id] BIGINT NULL,
  [created_by_user_name] NVARCHAR(100) NULL,
  CONSTRAINT [PK_discovery_tasks] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.email_events', N'U') IS NULL
CREATE TABLE [email_events] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [outreach_task_id] BIGINT NOT NULL,
  [customer_id] BIGINT NULL,
  [event_type] NVARCHAR(50) NOT NULL,
  [event_value] NVARCHAR(255) NULL,
  [event_source] NVARCHAR(100) NULL,
  [event_time] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [raw_payload] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_email_events] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.mail_accounts', N'U') IS NULL
CREATE TABLE [mail_accounts] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [account_name] NVARCHAR(100) NOT NULL,
  [email] NVARCHAR(255) NOT NULL,
  [auth_type] NVARCHAR(50) NOT NULL,
  [provider] NVARCHAR(50) NULL,
  [google_refresh_token] NVARCHAR(MAX) NULL,
  [google_access_token] NVARCHAR(MAX) NULL,
  [google_token_expiry] DATETIME2(0) NULL,
  [smtp_host] NVARCHAR(255) NULL,
  [smtp_port] INT NULL,
  [smtp_user] NVARCHAR(255) NULL,
  [smtp_pass] NVARCHAR(255) NULL,
  [secure] INT NOT NULL DEFAULT '1',
  [oauth_client_id] NVARCHAR(MAX) NULL,
  [oauth_client_secret] NVARCHAR(MAX) NULL,
  [oauth_refresh_token] NVARCHAR(MAX) NULL,
  [oauth_access_token] NVARCHAR(MAX) NULL,
  [daily_limit] INT NOT NULL,
  [used_today] INT NOT NULL,
  [status] NVARCHAR(50) NOT NULL,
  [remark] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_mail_accounts] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.outreach_tasks', N'U') IS NULL
CREATE TABLE [outreach_tasks] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NOT NULL,
  [mail_account_id] BIGINT NULL,
  [campaign_id] BIGINT NULL,
  [stage] NVARCHAR(50) NOT NULL,
  [task_type] NVARCHAR(50) NOT NULL,
  [priority] INT NOT NULL,
  [subject] NVARCHAR(500) NULL,
  [body] NVARCHAR(MAX) NULL,
  [review_status] NVARCHAR(50) NOT NULL,
  [send_status] NVARCHAR(50) NOT NULL,
  [read_status] NVARCHAR(50) NOT NULL,
  [reply_status] NVARCHAR(50) NOT NULL,
  [processing_status] NVARCHAR(50) NOT NULL,
  [scheduled_at] DATETIME2(0) NULL,
  [sent_at] DATETIME2(0) NULL,
  [provider_message_id] NVARCHAR(255) NULL,
  [provider_status] NVARCHAR(100) NULL,
  [open_track_token] NVARCHAR(255) NULL,
  [open_count] INT NOT NULL,
  [read_at] DATETIME2(0) NULL,
  [first_opened_at] DATETIME2(0) NULL,
  [last_opened_at] DATETIME2(0) NULL,
  [reply_at] DATETIME2(0) NULL,
  [reply_subject] NVARCHAR(500) NULL,
  [reply_excerpt] NVARCHAR(MAX) NULL,
  [error_message] NVARCHAR(MAX) NULL,
  [ai_strategy] NVARCHAR(100) NULL,
  [ai_model] NVARCHAR(100) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [assigned_to_user_id] NVARCHAR(64) NULL,
  [assigned_to_name] NVARCHAR(255) NULL,
  [updated_by] NVARCHAR(255) NULL,
  [created_by_user_id] BIGINT NULL,
  [created_by_user_name] NVARCHAR(100) NULL,
  [whatsapp_account_id] BIGINT NULL,
  [whatsapp_phone] NVARCHAR(100) NULL,
  CONSTRAINT [PK_outreach_tasks] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.parsed_pages', N'U') IS NULL
CREATE TABLE [parsed_pages] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [raw_page_id] BIGINT NOT NULL,
  [page_type] NVARCHAR(50) NULL,
  [title] NVARCHAR(500) NULL,
  [meta_description] NVARCHAR(MAX) NULL,
  [clean_text] NVARCHAR(MAX) NULL,
  [emails_json] NVARCHAR(MAX) NULL,
  [phones_json] NVARCHAR(MAX) NULL,
  [socials_json] NVARCHAR(MAX) NULL,
  [keyword_hits_json] NVARCHAR(MAX) NULL,
  [parsed_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_parsed_pages] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.raw_pages', N'U') IS NULL
CREATE TABLE [raw_pages] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [url] NVARCHAR(MAX) NOT NULL,
  [domain] NVARCHAR(255) NOT NULL,
  [source_type] NVARCHAR(50) NULL,
  [status_code] INT NULL,
  [raw_html] NVARCHAR(MAX) NULL,
  [content_hash] NVARCHAR(64) NULL,
  [fetched_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_raw_pages] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.source_tasks', N'U') IS NULL
CREATE TABLE [source_tasks] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [task_type] NVARCHAR(50) NOT NULL,
  [keyword] NVARCHAR(255) NOT NULL,
  [country] NVARCHAR(100) NULL,
  [source_engine] NVARCHAR(50) NULL,
  [status] NVARCHAR(50) NOT NULL DEFAULT 'pending',
  [next_run_at] DATETIME2(0) NULL,
  [last_run_at] DATETIME2(0) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  [created_by_user_id] BIGINT NULL,
  [created_by_user_name] NVARCHAR(100) NULL,
  CONSTRAINT [PK_source_tasks] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.tasks', N'U') IS NULL
CREATE TABLE [tasks] (
  [id] INT IDENTITY(1,1) NOT NULL,
  [keyword] NVARCHAR(255) NOT NULL,
  [country] NVARCHAR(100) NOT NULL,
  [status] NVARCHAR(20) NULL DEFAULT 'pending',
  [progress] INT NULL DEFAULT '0',
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [task_description] NVARCHAR(255) NULL,
  [created_by_user_id] BIGINT NULL,
  [created_by_user_name] NVARCHAR(100) NULL,
  CONSTRAINT [PK_tasks] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.user_action_logs', N'U') IS NULL
CREATE TABLE [user_action_logs] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [user_id] BIGINT NULL,
  [user_name] NVARCHAR(100) NULL,
  [action_type] NVARCHAR(80) NOT NULL,
  [action_target] NVARCHAR(80) NULL,
  [target_id] BIGINT NULL,
  [customer_id] BIGINT NULL,
  [task_id] BIGINT NULL,
  [action_result] NVARCHAR(100) NULL,
  [remark] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_user_action_logs] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.whatsapp_accounts', N'U') IS NULL
CREATE TABLE [whatsapp_accounts] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [account_name] NVARCHAR(255) NOT NULL,
  [phone_number_id] NVARCHAR(255) NOT NULL,
  [business_account_id] NVARCHAR(255) NULL,
  [access_token] NVARCHAR(MAX) NOT NULL,
  [verify_token] NVARCHAR(255) NOT NULL,
  [ai_endpoint] NVARCHAR(512) NULL,
  [daily_limit] INT NULL DEFAULT '100',
  [used_today] INT NULL DEFAULT '0',
  [status] NVARCHAR(50) NULL DEFAULT 'active',
  [remark] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [owner_user_id] BIGINT NULL,
  CONSTRAINT [PK_whatsapp_accounts] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.whatsapp_contacts', N'U') IS NULL
CREATE TABLE [whatsapp_contacts] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NULL,
  [phone] NVARCHAR(100) NOT NULL,
  [company_name] NVARCHAR(255) NULL,
  [contact_name] NVARCHAR(255) NULL,
  [country] NVARCHAR(100) NULL,
  [industry] NVARCHAR(255) NULL,
  [remark] NVARCHAR(MAX) NULL,
  [owner_user_id] BIGINT NULL,
  [status] NVARCHAR(50) NULL DEFAULT 'active',
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [updated_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  CONSTRAINT [PK_whatsapp_contacts] PRIMARY KEY ([id])
);
GO

IF OBJECT_ID(N'dbo.whatsapp_messages', N'U') IS NULL
CREATE TABLE [whatsapp_messages] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [customer_id] BIGINT NULL,
  [account_id] BIGINT NULL,
  [phone] NVARCHAR(100) NOT NULL,
  [direction] NVARCHAR(50) NOT NULL,
  [message_text] NVARCHAR(MAX) NULL,
  [ai_reply] NVARCHAR(MAX) NULL,
  [intent] NVARCHAR(100) NULL,
  [risk_level] NVARCHAR(50) NULL,
  [wa_message_id] NVARCHAR(255) NULL,
  [raw_payload] NVARCHAR(MAX) NULL,
  [created_at] DATETIME2(0) NULL DEFAULT GETDATE(),
  [operator_user_id] BIGINT NULL,
  [source_task_id] BIGINT NULL,
  CONSTRAINT [PK_whatsapp_messages] PRIMARY KEY ([id])
);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_profile_id' AND object_id = OBJECT_ID(N'dbo.ai_analysis_logs'))
    CREATE INDEX [idx_company_profile_id] ON [ai_analysis_logs] ([company_profile_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_input_hash' AND object_id = OBJECT_ID(N'dbo.ai_analysis_logs'))
    CREATE INDEX [idx_input_hash] ON [ai_analysis_logs] ([input_hash]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uk_app_users_username' AND object_id = OBJECT_ID(N'dbo.app_users'))
    CREATE UNIQUE INDEX [uk_app_users_username] ON [app_users] ([username]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_app_users_role' AND object_id = OBJECT_ID(N'dbo.app_users'))
    CREATE INDEX [idx_app_users_role] ON [app_users] ([role]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_app_users_status' AND object_id = OBJECT_ID(N'dbo.app_users'))
    CREATE INDEX [idx_app_users_status] ON [app_users] ([status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uk_company_intel_discovered_website' AND object_id = OBJECT_ID(N'dbo.company_intelligence_reports'))
    CREATE UNIQUE INDEX [uk_company_intel_discovered_website] ON [company_intelligence_reports] ([discovered_website_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uk_company_intel_customer' AND object_id = OBJECT_ID(N'dbo.company_intelligence_reports'))
    CREATE UNIQUE INDEX [uk_company_intel_customer] ON [company_intelligence_reports] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_intel_task' AND object_id = OBJECT_ID(N'dbo.company_intelligence_reports'))
    CREATE INDEX [idx_company_intel_task] ON [company_intelligence_reports] ([task_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_intel_domain' AND object_id = OBJECT_ID(N'dbo.company_intelligence_reports'))
    CREATE INDEX [idx_company_intel_domain] ON [company_intelligence_reports] ([domain]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_intel_score' AND object_id = OBJECT_ID(N'dbo.company_intelligence_reports'))
    CREATE INDEX [idx_company_intel_score] ON [company_intelligence_reports] ([intelligence_score]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_intel_status' AND object_id = OBJECT_ID(N'dbo.company_intelligence_reports'))
    CREATE INDEX [idx_company_intel_status] ON [company_intelligence_reports] ([report_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_intel_profile' AND object_id = OBJECT_ID(N'dbo.company_intelligence_reports'))
    CREATE INDEX [idx_company_intel_profile] ON [company_intelligence_reports] ([company_profile_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uniq_domain' AND object_id = OBJECT_ID(N'dbo.company_profiles'))
    CREATE UNIQUE INDEX [uniq_domain] ON [company_profiles] ([domain]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_type' AND object_id = OBJECT_ID(N'dbo.company_profiles'))
    CREATE INDEX [idx_company_type] ON [company_profiles] ([company_type]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_priority_score' AND object_id = OBJECT_ID(N'dbo.company_profiles'))
    CREATE INDEX [idx_priority_score] ON [company_profiles] ([priority_score]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_country_city' AND object_id = OBJECT_ID(N'dbo.company_profiles'))
    CREATE INDEX [idx_country_city] ON [company_profiles] ([country], [city]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_contact_email' AND object_id = OBJECT_ID(N'dbo.company_profiles'))
    CREATE INDEX [idx_contact_email] ON [company_profiles] ([contact_email]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_contact_phone' AND object_id = OBJECT_ID(N'dbo.company_profiles'))
    CREATE INDEX [idx_contact_phone] ON [company_profiles] ([contact_phone]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uniq_email' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE UNIQUE INDEX [uniq_email] ON [customers] ([email]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_name' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_company_name] ON [customers] ([company_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_country' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_country] ON [customers] ([country]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_industry' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_industry] ON [customers] ([industry]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_status' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_status] ON [customers] ([status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_stage' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_stage] ON [customers] ([stage]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_score' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_score] ON [customers] ([score]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_company_profile_id' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_company_profile_id] ON [customers] ([company_profile_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_domain' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_domain] ON [customers] ([domain]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_email' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_email] ON [customers] ([email]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_phone' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_phone] ON [customers] ([phone]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customers_owner_id' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_customers_owner_id] ON [customers] ([owner_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customers_owner_name' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_customers_owner_name] ON [customers] ([owner_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customers_assign_status' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_customers_assign_status] ON [customers] ([assign_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customers_transferable' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_customers_transferable] ON [customers] ([transferable]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customers_discovery_task_id' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_customers_discovery_task_id] ON [customers] ([discovery_task_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customers_discovery_task_user_id' AND object_id = OBJECT_ID(N'dbo.customers'))
    CREATE INDEX [idx_customers_discovery_task_user_id] ON [customers] ([discovery_task_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_assignment_customer_id' AND object_id = OBJECT_ID(N'dbo.customer_assignment_logs'))
    CREATE INDEX [idx_assignment_customer_id] ON [customer_assignment_logs] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_assignment_from_user_id' AND object_id = OBJECT_ID(N'dbo.customer_assignment_logs'))
    CREATE INDEX [idx_assignment_from_user_id] ON [customer_assignment_logs] ([from_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_assignment_to_user_id' AND object_id = OBJECT_ID(N'dbo.customer_assignment_logs'))
    CREATE INDEX [idx_assignment_to_user_id] ON [customer_assignment_logs] ([to_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_assignment_created_at' AND object_id = OBJECT_ID(N'dbo.customer_assignment_logs'))
    CREATE INDEX [idx_assignment_created_at] ON [customer_assignment_logs] ([created_at]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_id' AND object_id = OBJECT_ID(N'dbo.customer_interactions'))
    CREATE INDEX [idx_customer_id] ON [customer_interactions] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_interaction_type' AND object_id = OBJECT_ID(N'dbo.customer_interactions'))
    CREATE INDEX [idx_interaction_type] ON [customer_interactions] ([interaction_type]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_interactions_user_id' AND object_id = OBJECT_ID(N'dbo.customer_interactions'))
    CREATE INDEX [idx_customer_interactions_user_id] ON [customer_interactions] ([user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_interactions_user_name' AND object_id = OBJECT_ID(N'dbo.customer_interactions'))
    CREATE INDEX [idx_customer_interactions_user_name] ON [customer_interactions] ([user_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_interactions_result' AND object_id = OBJECT_ID(N'dbo.customer_interactions'))
    CREATE INDEX [idx_customer_interactions_result] ON [customer_interactions] ([result]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_interactions_created_at' AND object_id = OBJECT_ID(N'dbo.customer_interactions'))
    CREATE INDEX [idx_customer_interactions_created_at] ON [customer_interactions] ([created_at]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_id' AND object_id = OBJECT_ID(N'dbo.customer_trade_runs'))
    CREATE INDEX [idx_customer_id] ON [customer_trade_runs] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_status' AND object_id = OBJECT_ID(N'dbo.customer_trade_runs'))
    CREATE INDEX [idx_status] ON [customer_trade_runs] ([status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_query_name' AND object_id = OBJECT_ID(N'dbo.customer_trade_runs'))
    CREATE INDEX [idx_query_name] ON [customer_trade_runs] ([query_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uniq_raw_hash' AND object_id = OBJECT_ID(N'dbo.customer_trade_shipments'))
    CREATE UNIQUE INDEX [uniq_raw_hash] ON [customer_trade_shipments] ([raw_hash]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_id' AND object_id = OBJECT_ID(N'dbo.customer_trade_shipments'))
    CREATE INDEX [idx_customer_id] ON [customer_trade_shipments] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_summary_id' AND object_id = OBJECT_ID(N'dbo.customer_trade_shipments'))
    CREATE INDEX [idx_summary_id] ON [customer_trade_shipments] ([summary_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_query_name' AND object_id = OBJECT_ID(N'dbo.customer_trade_shipments'))
    CREATE INDEX [idx_query_name] ON [customer_trade_shipments] ([query_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_shipment_date' AND object_id = OBJECT_ID(N'dbo.customer_trade_shipments'))
    CREATE INDEX [idx_shipment_date] ON [customer_trade_shipments] ([shipment_date]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uniq_customer_provider' AND object_id = OBJECT_ID(N'dbo.customer_trade_summary'))
    CREATE UNIQUE INDEX [uniq_customer_provider] ON [customer_trade_summary] ([customer_id], [provider]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_query_status' AND object_id = OBJECT_ID(N'dbo.customer_trade_summary'))
    CREATE INDEX [idx_query_status] ON [customer_trade_summary] ([query_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_shipment_count' AND object_id = OBJECT_ID(N'dbo.customer_trade_summary'))
    CREATE INDEX [idx_shipment_count] ON [customer_trade_summary] ([shipment_count]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_query_name' AND object_id = OBJECT_ID(N'dbo.customer_trade_summary'))
    CREATE INDEX [idx_query_name] ON [customer_trade_summary] ([query_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_task_id' AND object_id = OBJECT_ID(N'dbo.discovered_websites'))
    CREATE INDEX [idx_task_id] ON [discovered_websites] ([task_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_keyword' AND object_id = OBJECT_ID(N'dbo.discovered_websites'))
    CREATE INDEX [idx_keyword] ON [discovered_websites] ([keyword]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_domain' AND object_id = OBJECT_ID(N'dbo.discovered_websites'))
    CREATE INDEX [idx_domain] ON [discovered_websites] ([domain]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_selected' AND object_id = OBJECT_ID(N'dbo.discovered_websites'))
    CREATE INDEX [idx_selected] ON [discovered_websites] ([is_selected]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_keyword' AND object_id = OBJECT_ID(N'dbo.discovery_tasks'))
    CREATE INDEX [idx_keyword] ON [discovery_tasks] ([keyword]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_status' AND object_id = OBJECT_ID(N'dbo.discovery_tasks'))
    CREATE INDEX [idx_status] ON [discovery_tasks] ([status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_discovery_tasks_created_by_user_id' AND object_id = OBJECT_ID(N'dbo.discovery_tasks'))
    CREATE INDEX [idx_discovery_tasks_created_by_user_id] ON [discovery_tasks] ([created_by_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_discovery_tasks_created_by_user_name' AND object_id = OBJECT_ID(N'dbo.discovery_tasks'))
    CREATE INDEX [idx_discovery_tasks_created_by_user_name] ON [discovery_tasks] ([created_by_user_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_email_events_outreach_task_id' AND object_id = OBJECT_ID(N'dbo.email_events'))
    CREATE INDEX [ix_email_events_outreach_task_id] ON [email_events] ([outreach_task_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_email_events_event_type' AND object_id = OBJECT_ID(N'dbo.email_events'))
    CREATE INDEX [ix_email_events_event_type] ON [email_events] ([event_type]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_email_events_customer_id' AND object_id = OBJECT_ID(N'dbo.email_events'))
    CREATE INDEX [ix_email_events_customer_id] ON [email_events] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_email_events_event_time' AND object_id = OBJECT_ID(N'dbo.email_events'))
    CREATE INDEX [ix_email_events_event_time] ON [email_events] ([event_time]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_mail_accounts_email' AND object_id = OBJECT_ID(N'dbo.mail_accounts'))
    CREATE UNIQUE INDEX [ix_mail_accounts_email] ON [mail_accounts] ([email]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_mail_accounts_status' AND object_id = OBJECT_ID(N'dbo.mail_accounts'))
    CREATE INDEX [ix_mail_accounts_status] ON [mail_accounts] ([status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_open_track_token' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE UNIQUE INDEX [ix_outreach_tasks_open_track_token] ON [outreach_tasks] ([open_track_token]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_send_status' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_send_status] ON [outreach_tasks] ([send_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_processing_status' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_processing_status] ON [outreach_tasks] ([processing_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_customer_id' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_customer_id] ON [outreach_tasks] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_campaign_id' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_campaign_id] ON [outreach_tasks] ([campaign_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_read_status' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_read_status] ON [outreach_tasks] ([read_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_priority' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_priority] ON [outreach_tasks] ([priority]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_review_status' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_review_status] ON [outreach_tasks] ([review_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_reply_status' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_reply_status] ON [outreach_tasks] ([reply_status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_provider_message_id' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_provider_message_id] ON [outreach_tasks] ([provider_message_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_task_type' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_task_type] ON [outreach_tasks] ([task_type]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_created_at' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_created_at] ON [outreach_tasks] ([created_at]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_stage' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_stage] ON [outreach_tasks] ([stage]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_outreach_tasks_mail_account_id' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [ix_outreach_tasks_mail_account_id] ON [outreach_tasks] ([mail_account_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_outreach_tasks_assigned_to_user_id' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [idx_outreach_tasks_assigned_to_user_id] ON [outreach_tasks] ([assigned_to_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_outreach_tasks_assigned_to_name' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [idx_outreach_tasks_assigned_to_name] ON [outreach_tasks] ([assigned_to_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_outreach_tasks_created_by_user_id' AND object_id = OBJECT_ID(N'dbo.outreach_tasks'))
    CREATE INDEX [idx_outreach_tasks_created_by_user_id] ON [outreach_tasks] ([created_by_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_raw_page_id' AND object_id = OBJECT_ID(N'dbo.parsed_pages'))
    CREATE INDEX [idx_raw_page_id] ON [parsed_pages] ([raw_page_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_domain' AND object_id = OBJECT_ID(N'dbo.raw_pages'))
    CREATE INDEX [idx_domain] ON [raw_pages] ([domain]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_content_hash' AND object_id = OBJECT_ID(N'dbo.raw_pages'))
    CREATE INDEX [idx_content_hash] ON [raw_pages] ([content_hash]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_task_type' AND object_id = OBJECT_ID(N'dbo.source_tasks'))
    CREATE INDEX [idx_task_type] ON [source_tasks] ([task_type]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_status' AND object_id = OBJECT_ID(N'dbo.source_tasks'))
    CREATE INDEX [idx_status] ON [source_tasks] ([status]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_source_tasks_created_by_user_id' AND object_id = OBJECT_ID(N'dbo.source_tasks'))
    CREATE INDEX [idx_source_tasks_created_by_user_id] ON [source_tasks] ([created_by_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_source_tasks_created_by_user_name' AND object_id = OBJECT_ID(N'dbo.source_tasks'))
    CREATE INDEX [idx_source_tasks_created_by_user_name] ON [source_tasks] ([created_by_user_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_tasks_created_by_user_id' AND object_id = OBJECT_ID(N'dbo.tasks'))
    CREATE INDEX [idx_tasks_created_by_user_id] ON [tasks] ([created_by_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_tasks_created_by_user_name' AND object_id = OBJECT_ID(N'dbo.tasks'))
    CREATE INDEX [idx_tasks_created_by_user_name] ON [tasks] ([created_by_user_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_user_action_logs_user_id' AND object_id = OBJECT_ID(N'dbo.user_action_logs'))
    CREATE INDEX [idx_user_action_logs_user_id] ON [user_action_logs] ([user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_user_action_logs_user_name' AND object_id = OBJECT_ID(N'dbo.user_action_logs'))
    CREATE INDEX [idx_user_action_logs_user_name] ON [user_action_logs] ([user_name]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_user_action_logs_action_type' AND object_id = OBJECT_ID(N'dbo.user_action_logs'))
    CREATE INDEX [idx_user_action_logs_action_type] ON [user_action_logs] ([action_type]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_user_action_logs_customer_id' AND object_id = OBJECT_ID(N'dbo.user_action_logs'))
    CREATE INDEX [idx_user_action_logs_customer_id] ON [user_action_logs] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_user_action_logs_task_id' AND object_id = OBJECT_ID(N'dbo.user_action_logs'))
    CREATE INDEX [idx_user_action_logs_task_id] ON [user_action_logs] ([task_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_user_action_logs_created_at' AND object_id = OBJECT_ID(N'dbo.user_action_logs'))
    CREATE INDEX [idx_user_action_logs_created_at] ON [user_action_logs] ([created_at]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'uniq_phone' AND object_id = OBJECT_ID(N'dbo.whatsapp_contacts'))
    CREATE UNIQUE INDEX [uniq_phone] ON [whatsapp_contacts] ([phone]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_id' AND object_id = OBJECT_ID(N'dbo.whatsapp_contacts'))
    CREATE INDEX [idx_customer_id] ON [whatsapp_contacts] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_owner_user_id' AND object_id = OBJECT_ID(N'dbo.whatsapp_contacts'))
    CREATE INDEX [idx_owner_user_id] ON [whatsapp_contacts] ([owner_user_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_customer_id' AND object_id = OBJECT_ID(N'dbo.whatsapp_messages'))
    CREATE INDEX [idx_customer_id] ON [whatsapp_messages] ([customer_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_account_id' AND object_id = OBJECT_ID(N'dbo.whatsapp_messages'))
    CREATE INDEX [idx_account_id] ON [whatsapp_messages] ([account_id]);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_phone' AND object_id = OBJECT_ID(N'dbo.whatsapp_messages'))
    CREATE INDEX [idx_phone] ON [whatsapp_messages] ([phone]);
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'fk_ai_logs_company_profile')
    ALTER TABLE [ai_analysis_logs] ADD CONSTRAINT [fk_ai_logs_company_profile] FOREIGN KEY ([company_profile_id])
        REFERENCES [company_profiles] ([id]) ON DELETE CASCADE;
GO
IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'fk_customer_interactions_customer')
    ALTER TABLE [customer_interactions] ADD CONSTRAINT [fk_customer_interactions_customer] FOREIGN KEY ([customer_id])
        REFERENCES [customers] ([id]) ON DELETE CASCADE;
GO
IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'fk_parsed_pages_raw_page')
    ALTER TABLE [parsed_pages] ADD CONSTRAINT [fk_parsed_pages_raw_page] FOREIGN KEY ([raw_page_id])
        REFERENCES [raw_pages] ([id]) ON DELETE CASCADE;
GO

IF OBJECT_ID(N'trg_app_users_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_app_users_updated_at_onupdate];
GO
CREATE TRIGGER [trg_app_users_updated_at_onupdate] ON [app_users] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [app_users] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_company_intelligence_reports_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_company_intelligence_reports_updated_at_onupdate];
GO
CREATE TRIGGER [trg_company_intelligence_reports_updated_at_onupdate] ON [company_intelligence_reports] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [company_intelligence_reports] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_company_profiles_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_company_profiles_updated_at_onupdate];
GO
CREATE TRIGGER [trg_company_profiles_updated_at_onupdate] ON [company_profiles] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [company_profiles] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_customers_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_customers_updated_at_onupdate];
GO
CREATE TRIGGER [trg_customers_updated_at_onupdate] ON [customers] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [customers] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_customer_interactions_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_customer_interactions_updated_at_onupdate];
GO
CREATE TRIGGER [trg_customer_interactions_updated_at_onupdate] ON [customer_interactions] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [customer_interactions] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_customer_trade_runs_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_customer_trade_runs_updated_at_onupdate];
GO
CREATE TRIGGER [trg_customer_trade_runs_updated_at_onupdate] ON [customer_trade_runs] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [customer_trade_runs] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_customer_trade_shipments_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_customer_trade_shipments_updated_at_onupdate];
GO
CREATE TRIGGER [trg_customer_trade_shipments_updated_at_onupdate] ON [customer_trade_shipments] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [customer_trade_shipments] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_customer_trade_summary_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_customer_trade_summary_updated_at_onupdate];
GO
CREATE TRIGGER [trg_customer_trade_summary_updated_at_onupdate] ON [customer_trade_summary] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [customer_trade_summary] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_discovery_tasks_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_discovery_tasks_updated_at_onupdate];
GO
CREATE TRIGGER [trg_discovery_tasks_updated_at_onupdate] ON [discovery_tasks] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [discovery_tasks] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_source_tasks_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_source_tasks_updated_at_onupdate];
GO
CREATE TRIGGER [trg_source_tasks_updated_at_onupdate] ON [source_tasks] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [source_tasks] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_tasks_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_tasks_updated_at_onupdate];
GO
CREATE TRIGGER [trg_tasks_updated_at_onupdate] ON [tasks] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [tasks] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_whatsapp_accounts_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_whatsapp_accounts_updated_at_onupdate];
GO
CREATE TRIGGER [trg_whatsapp_accounts_updated_at_onupdate] ON [whatsapp_accounts] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [whatsapp_accounts] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO

IF OBJECT_ID(N'trg_whatsapp_contacts_updated_at_onupdate', N'TR') IS NOT NULL DROP TRIGGER [trg_whatsapp_contacts_updated_at_onupdate];
GO
CREATE TRIGGER [trg_whatsapp_contacts_updated_at_onupdate] ON [whatsapp_contacts] AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    IF NOT UPDATE([updated_at]) OR NOT EXISTS (SELECT 1 FROM inserted) RETURN;
    UPDATE t SET t.[updated_at] = GETDATE()
    FROM [whatsapp_contacts] AS t INNER JOIN inserted AS i ON i.[id] = t.[id];
END
GO


-- =====================================================================
-- ERP 客户缓存（只读快照）：从外贸 ERP 的 rp_cusmas 拉取，双向不写回
-- 唯一键：erp_company + erp_cus_no，重复同步走 UPDATE
-- =====================================================================
IF OBJECT_ID(N'[erp_customer_cache]', N'U') IS NULL
BEGIN
CREATE TABLE [erp_customer_cache] (
  [id] BIGINT IDENTITY(1,1) NOT NULL,
  [erp_company] NVARCHAR(64) NOT NULL,
  [erp_cus_no] NVARCHAR(64) NOT NULL,
  [erp_cus_name] NVARCHAR(255) NULL,
  [short_name] NVARCHAR(255) NULL,
  [country] NVARCHAR(100) NULL,
  [contact_name] NVARCHAR(255) NULL,
  [phone] NVARCHAR(100) NULL,
  [mobile] NVARCHAR(100) NULL,
  [fax] NVARCHAR(100) NULL,
  [email] NVARCHAR(255) NULL,
  [address] NVARCHAR(500) NULL,
  [level] NVARCHAR(50) NULL,
  [saleman] NVARCHAR(64) NULL,
  [currency] NVARCHAR(50) NULL,
  [is_used] BIGINT NULL,
  [raw_json] NVARCHAR(MAX) NULL,
  [synced_at] DATETIME2(0) NOT NULL DEFAULT GETDATE(),
  CONSTRAINT [pk_erp_customer_cache] PRIMARY KEY ([id]),
  CONSTRAINT [uq_erp_customer_company_no] UNIQUE ([erp_company], [erp_cus_no])
);
CREATE INDEX [ix_erp_customer_cache_erp_company] ON [erp_customer_cache] ([erp_company]);
CREATE INDEX [ix_erp_customer_cache_erp_cus_no] ON [erp_customer_cache] ([erp_cus_no]);
CREATE INDEX [ix_erp_customer_cache_erp_cus_name] ON [erp_customer_cache] ([erp_cus_name]);
END
GO