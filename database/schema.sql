-- Chanzi TradeOS database schema
-- Contains table structures only; no customer or production data.

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

CREATE TABLE `ai_analysis_logs` (
  `id` bigint(20) NOT NULL,
  `company_profile_id` bigint(20) NOT NULL,
  `analysis_type` varchar(50) NOT NULL,
  `prompt_version` varchar(50) DEFAULT NULL,
  `input_hash` varchar(64) DEFAULT NULL,
  `result_json` json DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `app_users` (
  `id` bigint(20) NOT NULL,
  `username` varchar(100) NOT NULL,
  `display_name` varchar(100) NOT NULL,
  `password_hash` varchar(255) NOT NULL DEFAULT '',
  `role` varchar(50) NOT NULL DEFAULT 'sales',
  `status` varchar(50) NOT NULL DEFAULT 'active',
  `phone` varchar(50) DEFAULT NULL,
  `email` varchar(255) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `company_intelligence_reports` (
  `id` bigint(20) NOT NULL,
  `task_id` bigint(20) DEFAULT NULL,
  `discovered_website_id` bigint(20) DEFAULT NULL,
  `customer_id` bigint(20) DEFAULT NULL,
  `company_profile_id` bigint(20) DEFAULT NULL,
  `company_name` varchar(255) DEFAULT NULL,
  `domain` varchar(255) DEFAULT NULL,
  `candidate_url` text,
  `website` text,
  `source_engine` varchar(80) DEFAULT NULL,
  `site_type` varchar(80) DEFAULT NULL,
  `is_official_site` tinyint(1) DEFAULT '0',
  `report_status` varchar(50) DEFAULT 'pending',
  `error_message` text,
  `intelligence_score` int(11) DEFAULT '0',
  `lead_level` varchar(50) DEFAULT NULL,
  `website_score` int(11) DEFAULT '0',
  `sem_score` int(11) DEFAULT '0',
  `customs_score` int(11) DEFAULT '0',
  `entity_score` int(11) DEFAULT '0',
  `ads_strength` varchar(80) DEFAULT NULL,
  `google_ads_found` tinyint(1) DEFAULT '0',
  `google_ads_count` int(11) DEFAULT '0',
  `google_ads_verified_count` int(11) DEFAULT '0',
  `google_ads_advertiser_count` int(11) DEFAULT '0',
  `google_ads_first_shown` varchar(80) DEFAULT NULL,
  `google_ads_last_shown` varchar(80) DEFAULT NULL,
  `google_ads_advertisers` text,
  `google_ads_creatives` longtext,
  `website_summary` text,
  `sem_summary` text,
  `customs_summary` text,
  `entity_summary` text,
  `sales_angle` text,
  `pain_points` text,
  `next_action` text,
  `website_info_json` longtext,
  `sem_info_json` longtext,
  `business_listing_json` longtext,
  `customs_info_json` longtext,
  `raw_json` longtext,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `company_profiles` (
  `id` bigint(20) NOT NULL,
  `company_name` varchar(255) DEFAULT NULL,
  `company_name_raw` varchar(500) DEFAULT NULL,
  `company_name_normalized` varchar(500) DEFAULT NULL,
  `customs_query_name` varchar(500) DEFAULT NULL,
  `company_name_confidence` int(11) DEFAULT '0',
  `company_name_source` varchar(50) DEFAULT NULL,
  `company_name_guard_status` varchar(80) DEFAULT NULL,
  `company_name_guard_notes` text,
  `company_name_needs_cleanup` tinyint(1) NOT NULL DEFAULT '0',
  `domain` varchar(255) NOT NULL,
  `root_domain` varchar(255) DEFAULT NULL,
  `official_site_url` text,
  `source_page_url` text,
  `source_page_type` varchar(50) DEFAULT NULL,
  `website_guard_status` varchar(80) DEFAULT NULL,
  `is_official_site` tinyint(1) DEFAULT '1',
  `alibaba_url` text,
  `country` varchar(100) DEFAULT NULL,
  `city` varchar(100) DEFAULT NULL,
  `province` varchar(100) DEFAULT NULL,
  `address_line` varchar(255) DEFAULT NULL,
  `postal_code` varchar(50) DEFAULT NULL,
  `industry` varchar(100) DEFAULT NULL,
  `company_type` varchar(50) DEFAULT NULL,
  `company_size` varchar(100) DEFAULT NULL,
  `founded_year` varchar(20) DEFAULT NULL,
  `contact_email` varchar(255) DEFAULT NULL,
  `contact_phone` varchar(100) DEFAULT NULL,
  `contacts` json DEFAULT NULL,
  `phones` json DEFAULT NULL,
  `emails` json DEFAULT NULL,
  `contact_name` varchar(255) DEFAULT NULL,
  `contact_role` varchar(255) DEFAULT NULL,
  `contact_department` varchar(255) DEFAULT NULL,
  `whatsapp` varchar(100) DEFAULT NULL,
  `linkedin_url` text,
  `about_summary` text,
  `ai_summary` text,
  `trigger_deep_scrape` tinyint(1) NOT NULL DEFAULT '0',
  `export_signal_score` int(11) NOT NULL DEFAULT '0',
  `hiring_signal_score` int(11) NOT NULL DEFAULT '0',
  `priority_score` int(11) NOT NULL DEFAULT '0',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `main_products` text,
  `product_keywords` json DEFAULT NULL,
  `main_business` text,
  `oem_odm_supported` varchar(20) DEFAULT NULL,
  `pain_points` text
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `customers` (
  `id` bigint(20) NOT NULL,
  `company_profile_id` bigint(20) DEFAULT NULL,
  `company_name` varchar(255) DEFAULT NULL,
  `company_name_raw` varchar(500) DEFAULT NULL,
  `company_name_normalized` varchar(500) DEFAULT NULL,
  `customs_query_name` varchar(500) DEFAULT NULL,
  `company_name_confidence` int(11) DEFAULT '0',
  `website` varchar(500) DEFAULT NULL,
  `domain` varchar(255) DEFAULT NULL,
  `root_domain` varchar(255) DEFAULT NULL,
  `country` varchar(100) DEFAULT NULL,
  `province` varchar(100) DEFAULT NULL,
  `city_name` varchar(100) DEFAULT NULL,
  `address_line` varchar(255) DEFAULT NULL,
  `postal_code` varchar(50) DEFAULT NULL,
  `industry` varchar(100) DEFAULT NULL,
  `company_type` varchar(255) DEFAULT NULL,
  `contact_name` varchar(255) DEFAULT NULL,
  `contact_role` varchar(255) DEFAULT NULL,
  `contact_department` varchar(255) DEFAULT NULL,
  `email` varchar(255) DEFAULT NULL,
  `phone` varchar(100) DEFAULT NULL,
  `whatsapp` varchar(100) DEFAULT NULL,
  `linkedin_url` varchar(500) DEFAULT NULL,
  `source` varchar(100) DEFAULT NULL,
  `source_page_url` text,
  `source_page_type` varchar(50) DEFAULT NULL,
  `website_guard_status` varchar(80) DEFAULT NULL,
  `is_official_site` tinyint(1) DEFAULT '1',
  `status` varchar(50) DEFAULT 'new',
  `priority` varchar(50) DEFAULT 'normal',
  `tags` json DEFAULT NULL,
  `pain_points` text,
  `remark` text,
  `last_contacted_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `stage` varchar(50) DEFAULT 'discovered',
  `score` int(11) DEFAULT '0',
  `last_reply_at` datetime DEFAULT NULL,
  `unread_reply_count` int(11) DEFAULT '0',
  `last_interaction_type` varchar(50) DEFAULT NULL,
  `main_products` text,
  `ai_summary` text,
  `company_name_source` varchar(255) DEFAULT NULL,
  `company_name_guard_status` varchar(80) DEFAULT NULL,
  `company_name_guard_notes` text,
  `company_name_needs_cleanup` tinyint(1) NOT NULL DEFAULT '0',
  `contacts` json DEFAULT NULL,
  `phones` json DEFAULT NULL,
  `emails` json DEFAULT NULL,
  `trigger_deep_scrape` tinyint(1) NOT NULL DEFAULT '0',
  `owner_id` varchar(64) DEFAULT NULL COMMENT '负责人ID',
  `owner_name` varchar(255) DEFAULT NULL COMMENT '负责人名称',
  `assigned_at` datetime DEFAULT NULL COMMENT '分配时间',
  `assigned_by` varchar(255) DEFAULT NULL COMMENT '分配人',
  `assign_status` varchar(50) NOT NULL DEFAULT 'unassigned',
  `last_action_by_user_id` bigint(20) DEFAULT NULL,
  `last_action_by_user_name` varchar(100) DEFAULT NULL,
  `last_phone_result` varchar(100) DEFAULT NULL,
  `last_wechat_result` varchar(100) DEFAULT NULL,
  `transferable` tinyint(4) NOT NULL DEFAULT '0',
  `discovery_task_id` bigint(20) DEFAULT NULL COMMENT '来源找客户任务ID',
  `discovery_task_keyword` varchar(255) DEFAULT NULL COMMENT '来源找客户任务关键词',
  `discovery_task_user_id` bigint(20) DEFAULT NULL COMMENT '下任务人ID',
  `discovery_task_user_name` varchar(100) DEFAULT NULL COMMENT '下任务人名称'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `customer_assignment_logs` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) NOT NULL,
  `from_user_id` bigint(20) DEFAULT NULL,
  `from_user_name` varchar(100) DEFAULT NULL,
  `to_user_id` bigint(20) DEFAULT NULL,
  `to_user_name` varchar(100) DEFAULT NULL,
  `assigned_by_user_id` bigint(20) DEFAULT NULL,
  `assigned_by_user_name` varchar(100) DEFAULT NULL,
  `assign_type` varchar(50) NOT NULL DEFAULT 'manual',
  `reason` varchar(255) DEFAULT NULL,
  `remark` text,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `customer_interactions` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) NOT NULL,
  `interaction_type` varchar(50) NOT NULL,
  `content` text,
  `direction` varchar(20) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `user_id` bigint(20) DEFAULT NULL,
  `user_name` varchar(100) DEFAULT NULL,
  `result` varchar(100) DEFAULT NULL,
  `next_follow_at` datetime DEFAULT NULL,
  `duration_seconds` int(11) DEFAULT NULL,
  `can_reassign` tinyint(4) NOT NULL DEFAULT '0',
  `reassigned_to_user_id` bigint(20) DEFAULT NULL,
  `reassigned_to_user_name` varchar(100) DEFAULT NULL,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `customer_trade_runs` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) DEFAULT NULL,
  `provider` varchar(80) DEFAULT 'apify_importyeti',
  `actor_id` varchar(255) DEFAULT NULL,
  `apify_run_id` varchar(255) DEFAULT NULL,
  `dataset_id` varchar(255) DEFAULT NULL,
  `query_name` varchar(500) DEFAULT NULL,
  `status` varchar(50) DEFAULT 'pending',
  `input_json` longtext,
  `result_count` int(11) DEFAULT '0',
  `error_message` text,
  `started_at` datetime DEFAULT NULL,
  `finished_at` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `customer_trade_shipments` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) NOT NULL,
  `summary_id` bigint(20) DEFAULT NULL,
  `run_id` bigint(20) DEFAULT NULL,
  `provider` varchar(80) DEFAULT 'apify_importyeti',
  `record_type` varchar(80) DEFAULT NULL,
  `query_name` varchar(500) NOT NULL,
  `target_name` varchar(500) DEFAULT NULL,
  `target_url` varchar(800) DEFAULT NULL,
  `bol_number` varchar(255) DEFAULT NULL,
  `master_bill_of_lading` varchar(255) DEFAULT NULL,
  `carrier_code` varchar(80) DEFAULT NULL,
  `shipment_date` varchar(80) DEFAULT NULL,
  `arrival_date` varchar(80) DEFAULT NULL,
  `shipper_name` varchar(500) DEFAULT NULL,
  `consignee_name` varchar(500) DEFAULT NULL,
  `counterparty_name` varchar(500) DEFAULT NULL,
  `counterparty_url` varchar(800) DEFAULT NULL,
  `counterparty_country` varchar(120) DEFAULT NULL,
  `notify_party` varchar(500) DEFAULT NULL,
  `product_description` text,
  `hs_code` varchar(100) DEFAULT NULL,
  `quantity` varchar(100) DEFAULT NULL,
  `quantity_unit` varchar(80) DEFAULT NULL,
  `weight` varchar(100) DEFAULT NULL,
  `weight_kg` decimal(18,3) DEFAULT NULL,
  `container_count` int(11) DEFAULT NULL,
  `vessel` varchar(255) DEFAULT NULL,
  `origin_port` varchar(255) DEFAULT NULL,
  `destination_port` varchar(255) DEFAULT NULL,
  `origin_country` varchar(120) DEFAULT NULL,
  `destination_country` varchar(120) DEFAULT NULL,
  `source_url` varchar(800) DEFAULT NULL,
  `raw_hash` varchar(64) DEFAULT NULL,
  `raw_json` longtext,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `customer_trade_summary` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) NOT NULL,
  `provider` varchar(80) DEFAULT 'apify_importyeti',
  `query_name` varchar(500) NOT NULL,
  `company_name` varchar(500) DEFAULT NULL,
  `domain` varchar(255) DEFAULT NULL,
  `website` varchar(500) DEFAULT NULL,
  `query_status` varchar(50) DEFAULT 'pending',
  `shipment_count` int(11) DEFAULT '0',
  `buyer_count` int(11) DEFAULT '0',
  `supplier_count` int(11) DEFAULT '0',
  `first_shipment_date` varchar(50) DEFAULT NULL,
  `last_shipment_date` varchar(50) DEFAULT NULL,
  `buyers_json` longtext,
  `suppliers_json` longtext,
  `product_descriptions_json` longtext,
  `ports_json` longtext,
  `countries_json` longtext,
  `latest_run_id` bigint(20) DEFAULT NULL,
  `raw_json` longtext,
  `error_message` text,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `discovered_websites` (
  `id` bigint(20) NOT NULL,
  `task_id` bigint(20) DEFAULT NULL,
  `keyword` varchar(255) NOT NULL,
  `candidate_url` varchar(500) NOT NULL,
  `domain` varchar(255) DEFAULT NULL,
  `title` varchar(500) DEFAULT NULL,
  `source_engine` varchar(50) DEFAULT NULL,
  `is_platform` tinyint(1) DEFAULT '0',
  `is_selected` tinyint(1) DEFAULT '0',
  `confidence_score` int(11) DEFAULT '0',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `global_rank` int(11) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `discovery_tasks` (
  `id` bigint(20) NOT NULL,
  `keyword` varchar(255) NOT NULL,
  `country` varchar(100) DEFAULT NULL,
  `source_engine` varchar(50) DEFAULT NULL,
  `status` varchar(50) DEFAULT 'pending',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `start_index` int(11) NOT NULL DEFAULT '30',
  `current_step` varchar(50) DEFAULT NULL,
  `progress_percent` int(11) NOT NULL DEFAULT '0',
  `latest_message` varchar(255) DEFAULT NULL,
  `is_archived` tinyint(1) NOT NULL DEFAULT '0' COMMENT '是否归档：0否 1是',
  `total_found` int(11) NOT NULL DEFAULT '0',
  `total_parsed` int(11) NOT NULL DEFAULT '0',
  `total_built` int(11) NOT NULL DEFAULT '0',
  `error_message` varchar(500) DEFAULT NULL,
  `created_by_user_id` bigint(20) DEFAULT NULL,
  `created_by_user_name` varchar(100) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `email_events` (
  `id` bigint(20) NOT NULL,
  `outreach_task_id` bigint(20) NOT NULL,
  `customer_id` bigint(20) DEFAULT NULL,
  `event_type` varchar(50) NOT NULL,
  `event_value` varchar(255) DEFAULT NULL,
  `event_source` varchar(100) DEFAULT NULL,
  `event_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `raw_payload` text,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `mail_accounts` (
  `id` bigint(20) NOT NULL,
  `account_name` varchar(100) NOT NULL,
  `email` varchar(255) NOT NULL,
  `auth_type` varchar(50) NOT NULL,
  `provider` varchar(50) DEFAULT NULL,
  `google_refresh_token` text,
  `google_access_token` text,
  `google_token_expiry` datetime DEFAULT NULL,
  `smtp_host` varchar(255) DEFAULT NULL,
  `smtp_port` int(11) DEFAULT NULL,
  `smtp_user` varchar(255) DEFAULT NULL,
  `smtp_pass` varchar(255) DEFAULT NULL,
  `secure` int(11) NOT NULL DEFAULT '1',
  `oauth_client_id` text,
  `oauth_client_secret` text,
  `oauth_refresh_token` text,
  `oauth_access_token` text,
  `daily_limit` int(11) NOT NULL,
  `used_today` int(11) NOT NULL,
  `status` varchar(50) NOT NULL,
  `remark` text,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `outreach_tasks` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) NOT NULL,
  `mail_account_id` bigint(20) DEFAULT NULL,
  `campaign_id` bigint(20) DEFAULT NULL,
  `stage` varchar(50) NOT NULL,
  `task_type` varchar(50) NOT NULL,
  `priority` int(11) NOT NULL,
  `subject` varchar(500) DEFAULT NULL,
  `body` text,
  `review_status` varchar(50) NOT NULL,
  `send_status` varchar(50) NOT NULL,
  `read_status` varchar(50) NOT NULL,
  `reply_status` varchar(50) NOT NULL,
  `processing_status` varchar(50) NOT NULL,
  `scheduled_at` datetime DEFAULT NULL,
  `sent_at` datetime DEFAULT NULL,
  `provider_message_id` varchar(255) DEFAULT NULL,
  `provider_status` varchar(100) DEFAULT NULL,
  `open_track_token` varchar(255) DEFAULT NULL,
  `open_count` int(11) NOT NULL,
  `read_at` datetime DEFAULT NULL,
  `first_opened_at` datetime DEFAULT NULL,
  `last_opened_at` datetime DEFAULT NULL,
  `reply_at` datetime DEFAULT NULL,
  `reply_subject` varchar(500) DEFAULT NULL,
  `reply_excerpt` text,
  `error_message` text,
  `ai_strategy` varchar(100) DEFAULT NULL,
  `ai_model` varchar(100) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `assigned_to_user_id` varchar(64) DEFAULT NULL COMMENT '负责人ID',
  `assigned_to_name` varchar(255) DEFAULT NULL COMMENT '负责人名称',
  `updated_by` varchar(255) DEFAULT NULL COMMENT '最后更新人',
  `created_by_user_id` bigint(20) DEFAULT NULL,
  `created_by_user_name` varchar(100) DEFAULT NULL,
  `whatsapp_account_id` bigint(20) DEFAULT NULL,
  `whatsapp_phone` varchar(100) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `parsed_pages` (
  `id` bigint(20) NOT NULL,
  `raw_page_id` bigint(20) NOT NULL,
  `page_type` varchar(50) DEFAULT NULL,
  `title` varchar(500) DEFAULT NULL,
  `meta_description` text,
  `clean_text` longtext,
  `emails_json` json DEFAULT NULL,
  `phones_json` json DEFAULT NULL,
  `socials_json` json DEFAULT NULL,
  `keyword_hits_json` json DEFAULT NULL,
  `parsed_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `raw_pages` (
  `id` bigint(20) NOT NULL,
  `url` text NOT NULL,
  `domain` varchar(255) NOT NULL,
  `source_type` varchar(50) DEFAULT NULL,
  `status_code` int(11) DEFAULT NULL,
  `raw_html` longtext,
  `content_hash` varchar(64) DEFAULT NULL,
  `fetched_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `source_tasks` (
  `id` bigint(20) NOT NULL,
  `task_type` varchar(50) NOT NULL,
  `keyword` varchar(255) NOT NULL,
  `country` varchar(100) DEFAULT NULL,
  `source_engine` varchar(50) DEFAULT NULL,
  `status` varchar(50) NOT NULL DEFAULT 'pending',
  `next_run_at` datetime DEFAULT NULL,
  `last_run_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `created_by_user_id` bigint(20) DEFAULT NULL,
  `created_by_user_name` varchar(100) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `tasks` (
  `id` int(11) NOT NULL,
  `keyword` varchar(255) NOT NULL,
  `country` varchar(100) NOT NULL,
  `status` varchar(20) DEFAULT 'pending',
  `progress` int(11) DEFAULT '0',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `task_description` varchar(255) DEFAULT NULL,
  `created_by_user_id` bigint(20) DEFAULT NULL,
  `created_by_user_name` varchar(100) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `user_action_logs` (
  `id` bigint(20) NOT NULL,
  `user_id` bigint(20) DEFAULT NULL,
  `user_name` varchar(100) DEFAULT NULL,
  `action_type` varchar(80) NOT NULL,
  `action_target` varchar(80) DEFAULT NULL,
  `target_id` bigint(20) DEFAULT NULL,
  `customer_id` bigint(20) DEFAULT NULL,
  `task_id` bigint(20) DEFAULT NULL,
  `action_result` varchar(100) DEFAULT NULL,
  `remark` text,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `whatsapp_accounts` (
  `id` bigint(20) NOT NULL,
  `account_name` varchar(255) NOT NULL,
  `phone_number_id` varchar(255) NOT NULL,
  `business_account_id` varchar(255) DEFAULT NULL,
  `access_token` text NOT NULL,
  `verify_token` varchar(255) NOT NULL,
  `ai_endpoint` varchar(512) DEFAULT NULL,
  `daily_limit` int(11) DEFAULT '100',
  `used_today` int(11) DEFAULT '0',
  `status` varchar(50) DEFAULT 'active',
  `remark` text,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `owner_user_id` bigint(20) DEFAULT NULL COMMENT '绑定该WhatsApp账号的用户ID'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `whatsapp_contacts` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) DEFAULT NULL COMMENT '关联 customers.id，可为空',
  `phone` varchar(100) NOT NULL,
  `company_name` varchar(255) DEFAULT NULL,
  `contact_name` varchar(255) DEFAULT NULL,
  `country` varchar(100) DEFAULT NULL,
  `industry` varchar(255) DEFAULT NULL,
  `remark` text,
  `owner_user_id` bigint(20) DEFAULT NULL COMMENT '添加人/归属人',
  `status` varchar(50) DEFAULT 'active',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `whatsapp_messages` (
  `id` bigint(20) NOT NULL,
  `customer_id` bigint(20) DEFAULT NULL,
  `account_id` bigint(20) DEFAULT NULL,
  `phone` varchar(100) NOT NULL,
  `direction` varchar(50) NOT NULL,
  `message_text` text,
  `ai_reply` text,
  `intent` varchar(100) DEFAULT NULL,
  `risk_level` varchar(50) DEFAULT NULL,
  `wa_message_id` varchar(255) DEFAULT NULL,
  `raw_payload` json DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `operator_user_id` bigint(20) DEFAULT NULL COMMENT '操作人/回复人用户ID',
  `source_task_id` bigint(20) DEFAULT NULL COMMENT '来源任务ID'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `ai_analysis_logs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_company_profile_id` (`company_profile_id`),
  ADD KEY `idx_input_hash` (`input_hash`);

ALTER TABLE `app_users`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uk_app_users_username` (`username`),
  ADD KEY `idx_app_users_role` (`role`),
  ADD KEY `idx_app_users_status` (`status`);

ALTER TABLE `company_intelligence_reports`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uk_company_intel_discovered_website` (`discovered_website_id`),
  ADD UNIQUE KEY `uk_company_intel_customer` (`customer_id`),
  ADD KEY `idx_company_intel_task` (`task_id`),
  ADD KEY `idx_company_intel_domain` (`domain`),
  ADD KEY `idx_company_intel_score` (`intelligence_score`),
  ADD KEY `idx_company_intel_status` (`report_status`),
  ADD KEY `idx_company_intel_profile` (`company_profile_id`);

ALTER TABLE `company_profiles`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uniq_domain` (`domain`),
  ADD KEY `idx_company_type` (`company_type`),
  ADD KEY `idx_priority_score` (`priority_score`),
  ADD KEY `idx_country_city` (`country`,`city`),
  ADD KEY `idx_contact_email` (`contact_email`),
  ADD KEY `idx_contact_phone` (`contact_phone`);

ALTER TABLE `customers`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uniq_email` (`email`),
  ADD KEY `idx_company_name` (`company_name`),
  ADD KEY `idx_country` (`country`),
  ADD KEY `idx_industry` (`industry`),
  ADD KEY `idx_status` (`status`),
  ADD KEY `idx_stage` (`stage`),
  ADD KEY `idx_score` (`score`),
  ADD KEY `idx_company_profile_id` (`company_profile_id`),
  ADD KEY `idx_domain` (`domain`),
  ADD KEY `idx_email` (`email`),
  ADD KEY `idx_phone` (`phone`),
  ADD KEY `idx_customers_owner_id` (`owner_id`),
  ADD KEY `idx_customers_owner_name` (`owner_name`),
  ADD KEY `idx_customers_assign_status` (`assign_status`),
  ADD KEY `idx_customers_transferable` (`transferable`),
  ADD KEY `idx_customers_discovery_task_id` (`discovery_task_id`),
  ADD KEY `idx_customers_discovery_task_user_id` (`discovery_task_user_id`);

ALTER TABLE `customer_assignment_logs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_assignment_customer_id` (`customer_id`),
  ADD KEY `idx_assignment_from_user_id` (`from_user_id`),
  ADD KEY `idx_assignment_to_user_id` (`to_user_id`),
  ADD KEY `idx_assignment_created_at` (`created_at`);

ALTER TABLE `customer_interactions`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_customer_id` (`customer_id`),
  ADD KEY `idx_interaction_type` (`interaction_type`),
  ADD KEY `idx_customer_interactions_user_id` (`user_id`),
  ADD KEY `idx_customer_interactions_user_name` (`user_name`),
  ADD KEY `idx_customer_interactions_result` (`result`),
  ADD KEY `idx_customer_interactions_created_at` (`created_at`);

ALTER TABLE `customer_trade_runs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_customer_id` (`customer_id`),
  ADD KEY `idx_status` (`status`),
  ADD KEY `idx_query_name` (`query_name`);

ALTER TABLE `customer_trade_shipments`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uniq_raw_hash` (`raw_hash`),
  ADD KEY `idx_customer_id` (`customer_id`),
  ADD KEY `idx_summary_id` (`summary_id`),
  ADD KEY `idx_query_name` (`query_name`),
  ADD KEY `idx_shipment_date` (`shipment_date`);

ALTER TABLE `customer_trade_summary`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uniq_customer_provider` (`customer_id`,`provider`),
  ADD KEY `idx_query_status` (`query_status`),
  ADD KEY `idx_shipment_count` (`shipment_count`),
  ADD KEY `idx_query_name` (`query_name`);

ALTER TABLE `discovered_websites`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_task_id` (`task_id`),
  ADD KEY `idx_keyword` (`keyword`),
  ADD KEY `idx_domain` (`domain`),
  ADD KEY `idx_selected` (`is_selected`);

ALTER TABLE `discovery_tasks`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_keyword` (`keyword`),
  ADD KEY `idx_status` (`status`),
  ADD KEY `idx_discovery_tasks_created_by_user_id` (`created_by_user_id`),
  ADD KEY `idx_discovery_tasks_created_by_user_name` (`created_by_user_name`);

ALTER TABLE `email_events`
  ADD PRIMARY KEY (`id`),
  ADD KEY `ix_email_events_outreach_task_id` (`outreach_task_id`),
  ADD KEY `ix_email_events_event_type` (`event_type`),
  ADD KEY `ix_email_events_customer_id` (`customer_id`),
  ADD KEY `ix_email_events_event_time` (`event_time`);

ALTER TABLE `mail_accounts`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `ix_mail_accounts_email` (`email`),
  ADD KEY `ix_mail_accounts_status` (`status`);

ALTER TABLE `outreach_tasks`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `ix_outreach_tasks_open_track_token` (`open_track_token`),
  ADD KEY `ix_outreach_tasks_send_status` (`send_status`),
  ADD KEY `ix_outreach_tasks_processing_status` (`processing_status`),
  ADD KEY `ix_outreach_tasks_customer_id` (`customer_id`),
  ADD KEY `ix_outreach_tasks_campaign_id` (`campaign_id`),
  ADD KEY `ix_outreach_tasks_read_status` (`read_status`),
  ADD KEY `ix_outreach_tasks_priority` (`priority`),
  ADD KEY `ix_outreach_tasks_review_status` (`review_status`),
  ADD KEY `ix_outreach_tasks_reply_status` (`reply_status`),
  ADD KEY `ix_outreach_tasks_provider_message_id` (`provider_message_id`),
  ADD KEY `ix_outreach_tasks_task_type` (`task_type`),
  ADD KEY `ix_outreach_tasks_created_at` (`created_at`),
  ADD KEY `ix_outreach_tasks_stage` (`stage`),
  ADD KEY `ix_outreach_tasks_mail_account_id` (`mail_account_id`),
  ADD KEY `idx_outreach_tasks_assigned_to_user_id` (`assigned_to_user_id`),
  ADD KEY `idx_outreach_tasks_assigned_to_name` (`assigned_to_name`),
  ADD KEY `idx_outreach_tasks_created_by_user_id` (`created_by_user_id`);

ALTER TABLE `parsed_pages`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_raw_page_id` (`raw_page_id`);

ALTER TABLE `raw_pages`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_domain` (`domain`),
  ADD KEY `idx_content_hash` (`content_hash`);

ALTER TABLE `source_tasks`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_task_type` (`task_type`),
  ADD KEY `idx_status` (`status`),
  ADD KEY `idx_source_tasks_created_by_user_id` (`created_by_user_id`),
  ADD KEY `idx_source_tasks_created_by_user_name` (`created_by_user_name`);

ALTER TABLE `tasks`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_tasks_created_by_user_id` (`created_by_user_id`),
  ADD KEY `idx_tasks_created_by_user_name` (`created_by_user_name`);

ALTER TABLE `user_action_logs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_user_action_logs_user_id` (`user_id`),
  ADD KEY `idx_user_action_logs_user_name` (`user_name`),
  ADD KEY `idx_user_action_logs_action_type` (`action_type`),
  ADD KEY `idx_user_action_logs_customer_id` (`customer_id`),
  ADD KEY `idx_user_action_logs_task_id` (`task_id`),
  ADD KEY `idx_user_action_logs_created_at` (`created_at`);

ALTER TABLE `whatsapp_accounts`
  ADD PRIMARY KEY (`id`);

ALTER TABLE `whatsapp_contacts`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uniq_phone` (`phone`),
  ADD KEY `idx_customer_id` (`customer_id`),
  ADD KEY `idx_owner_user_id` (`owner_user_id`);

ALTER TABLE `whatsapp_messages`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_customer_id` (`customer_id`),
  ADD KEY `idx_account_id` (`account_id`),
  ADD KEY `idx_phone` (`phone`);

ALTER TABLE `ai_analysis_logs`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `app_users`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `company_intelligence_reports`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `company_profiles`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `customers`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `customer_assignment_logs`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `customer_interactions`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `customer_trade_runs`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `customer_trade_shipments`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `customer_trade_summary`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `discovered_websites`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `discovery_tasks`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `email_events`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `mail_accounts`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `outreach_tasks`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `parsed_pages`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `raw_pages`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `source_tasks`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `tasks`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

ALTER TABLE `user_action_logs`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `whatsapp_accounts`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `whatsapp_contacts`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `whatsapp_messages`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

ALTER TABLE `ai_analysis_logs`
  ADD CONSTRAINT `fk_ai_logs_company_profile` FOREIGN KEY (`company_profile_id`) REFERENCES `company_profiles` (`id`) ON DELETE CASCADE;

ALTER TABLE `customer_interactions`
  ADD CONSTRAINT `fk_customer_interactions_customer` FOREIGN KEY (`customer_id`) REFERENCES `customers` (`id`) ON DELETE CASCADE;

ALTER TABLE `parsed_pages`
  ADD CONSTRAINT `fk_parsed_pages_raw_page` FOREIGN KEY (`raw_page_id`) REFERENCES `raw_pages` (`id`) ON DELETE CASCADE;

SET FOREIGN_KEY_CHECKS = 1;
