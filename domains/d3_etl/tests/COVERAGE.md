# D3 coverage map

Every entry maps a requirement, a coupling edge or a global invariant of `domains/d3_etl` to the
hidden acceptance tests that exercise it. Generated from the collected suite with all 32
requirements and all five invariants selected; the same suite is collected for every random task
configuration and the markers (`reqs`, `absent`, `inv`) deselect tests that do not apply.

A requirement row lists its dedicated tests (`test_rNN_*`). Coupled behaviour is covered by the
edge tests in the second table; errors and positions that are shared by several requirements are
covered by the tests in the invariant table and by the tests named after the other requirement.

## Core

Core behaviour (no requirement or invariant marker):

- `test_bad_step_missing_parameter`
- `test_bad_step_unknown_op`
- `test_bad_step_unknown_parameter`
- `test_bad_type_in_condition`
- `test_decimal_keeps_written_scale`
- `test_default_input_is_the_previous_step`
- `test_duplicate_id`
- `test_empty_pipeline_validates_and_runs`
- `test_filter_and_or_not`
- `test_filter_counts_filtered`
- `test_filter_decimal_and_timestamp_literals_are_strings`
- `test_filter_int_comparisons`
- `test_filter_not_of_null_comparison_is_true`
- `test_filter_null_comparisons_are_false`
- `test_int_format_is_strict`
- `test_missing_input`
- `test_naive_timestamp_depends_on_g2`
- `test_null_literal`
- `test_null_written_as_an_empty_field`
- `test_outputs_are_text_files`
- `test_quoted_null_literal_is_text`
- `test_read_csv_bad_row_field_count`
- `test_read_csv_bad_value_names_the_column`
- `test_read_csv_crlf_line_endings`
- `test_read_csv_empty_field_is_null`
- `test_read_csv_header_is_line_one`
- `test_read_csv_header_order_does_not_matter`
- `test_read_csv_line_numbers_count_physical_lines`
- `test_read_csv_parses_values_and_schema_order`
- `test_read_csv_rfc4180_quoting`
- `test_read_csv_rows_in_counts_data_lines`
- `test_report_order_and_counters`
- `test_rows_keep_their_input_order`
- `test_run_raises_with_the_validate_issues`
- `test_select_keeps_values_and_types`
- `test_select_orders_and_renames`
- `test_str_keeps_text_verbatim`
- `test_timestamp_with_offset_converts_to_utc`
- `test_unknown_column_in_select`
- `test_unknown_step`
- `test_validation_issues_come_before_missing_input`
- `test_write_csv_columns_subset`
- `test_write_csv_empty_stream_writes_the_header`
- `test_write_csv_exact_bytes`
- `test_write_csv_passes_the_stream_on`

## Requirements

### R01 CSV dialects

- `test_r01_bytes_are_decoded_with_the_encoding`
- `test_r01_custom_delimiters`
- `test_r01_defaults_are_comma_and_utf8`
- `test_r01_delimiter_inside_quoted_field`
- `test_r01_invalid_bytes_make_the_line_a_bad_row`
- `test_r01_utf8_sig_skips_a_leading_bom`
- `test_r01_utf8_sig_skips_a_leading_bom_in_a_str_input`

### R02 JSON Lines input

- `test_r02_absent_and_json_null_are_null`
- `test_r02_empty_and_whitespace_lines_are_skipped_and_not_counted`
- `test_r02_flat_objects_and_schema_order`
- `test_r02_invalid_json_is_bad_row_at_its_line`
- `test_r02_json_number_decimal_keeps_the_written_scale`
- `test_r02_nested_objects_are_flattened`
- `test_r02_wrong_json_type_is_bad_value`

### R03 Fixed-width input

- `test_r03_bad_value_names_the_field`
- `test_r03_empty_field_is_null`
- `test_r03_fields_are_cut_and_stripped`
- `test_r03_no_header_line_numbers_start_at_one`
- `test_r03_only_spaces_are_stripped`
- `test_r03_short_line_is_bad_row`
- `test_r03_types_are_parsed_per_field`

### R04 Multiple input files

- `test_r04_columns_are_matched_by_name`
- `test_r04_exact_path_without_a_star_still_works`
- `test_r04_glob_concatenates_in_ascending_path_order`
- `test_r04_glob_order_compares_paths_by_code_points`
- `test_r04_no_matching_file_is_missing_input`
- `test_r04_reject_source_names_the_actual_file`
- `test_r04_star_does_not_cross_a_slash`

### R05 Type formats

- `test_r05_date_and_plain_timestamp_side_by_side`
- `test_r05_date_is_read_with_the_task_format`
- `test_r05_date_that_does_not_match_the_format_is_bad_value`
- `test_r05_decimal_separator`
- `test_r05_timestamp_format_written_as_utc_z`
- `test_r05_timestamp_with_the_task_format`
- `test_r05_wrong_decimal_separator_is_bad_value`

### R06 Schema evolution

- `test_r06_default_is_parsed_as_the_column_type`
- `test_r06_default_on_extra_comes_from_the_task`
- `test_r06_jsonl_default_fills_each_object_separately`
- `test_r06_missing_column_is_filled_with_its_default`
- `test_r06_missing_column_without_default_is_null`
- `test_r06_on_extra_error_rejects_every_row_of_the_file`
- `test_r06_on_extra_ignore`
- `test_r06_read_fixed_ignores_defaults_and_on_extra`

### R07 Allowed values

- `test_r07_allowed_values_pass_exactly`
- `test_r07_allowed_with_several_values_and_rejects_among_them`
- `test_r07_comparison_is_case_sensitive_by_default`
- `test_r07_ignore_case_replaces_with_the_first_allowed_spelling`
- `test_r07_null_is_always_allowed`
- `test_r07_other_value_is_not_allowed`

### R08 Primary keys

- `test_r08_default_policy_comes_from_the_task`
- `test_r08_multi_column_key`
- `test_r08_null_key_is_checked_before_duplicates`
- `test_r08_null_key_is_rejected`
- `test_r08_on_duplicate_first`
- `test_r08_on_duplicate_last`
- `test_r08_on_duplicate_reject`
- `test_r08_without_a_key_keeps_duplicates`

### R09 Computed columns

- `test_r09_appends_new_columns_in_the_given_order`
- `test_r09_concat_and_if`
- `test_r09_concat_turns_values_into_text`
- `test_r09_decimal_arithmetic_scales`
- `test_r09_division_by_zero_and_null_arithmetic_are_null`
- `test_r09_division_uses_div_scale_and_half_even`
- `test_r09_if_branches_must_have_the_same_type`
- `test_r09_replaces_an_existing_column_in_place`

### R10 Grouping

- `test_r10_aggregate_types`
- `test_r10_avg_uses_avg_scale_and_half_even`
- `test_r10_count_distinct_ignores_nulls`
- `test_r10_count_without_column_versus_count_of_a_column`
- `test_r10_groups_ascending_with_nulls_last`
- `test_r10_groups_by_several_columns`
- `test_r10_sum_min_max_ignore_nulls_and_are_null_over_nulls`
- `test_r10_sum_of_decimals_keeps_the_largest_scale`

### R11 Joins

- `test_r11_inner_join_orders_by_left_then_right_input`
- `test_r11_inner_unmatched_left_rows_count_as_filtered`
- `test_r11_left_join_fills_right_columns_with_null`
- `test_r11_null_keys_never_match`
- `test_r11_right_columns_are_suffixed_and_join_columns_dropped`
- `test_r11_rows_in_excludes_the_right_side`
- `test_r11_unknown_right_step_is_an_issue`

### R12 Window functions

- `test_r12_descending_order`
- `test_r12_lag_offsets`
- `test_r12_nulls_sort_last_ascending_and_first_descending`
- `test_r12_partitions_are_independent`
- `test_r12_rank_versus_dense_rank_with_ties`
- `test_r12_row_number_breaks_ties_by_input_order`
- `test_r12_rows_stay_in_input_order_with_their_ranks`
- `test_r12_running_sum_skips_nulls_and_lag_defaults_to_one`

### R13 Deduplication

- `test_r13_keep_first_stays_at_the_first_row`
- `test_r13_keep_last_emits_the_last_row_at_the_first_position`
- `test_r13_keep_max_and_min`
- `test_r13_max_ties_keep_the_earliest_row`
- `test_r13_null_keys_are_never_duplicates`
- `test_r13_null_never_wins`
- `test_r13_removed_rows_count_as_filtered`

### R14 Pivot and unpivot

- `test_r14_null_index_value_forms_its_own_row_last`
- `test_r14_pivot_and_unpivot_new_columns_must_not_collide`
- `test_r14_pivot_columns_and_rows_are_ascending`
- `test_r14_pivot_count_and_first`
- `test_r14_pivot_null_column_values_are_filtered`
- `test_r14_pivot_sum_of_a_cell`
- `test_r14_unpivot_mixed_types_are_bad_type`
- `test_r14_unpivot_one_row_per_column_in_order`

### R15 Time windows

- `test_r15_bucket_keeps_row_order_and_appends_the_column`
- `test_r15_bucket_size_comes_from_the_task`
- `test_r15_buckets_align_to_the_epoch`
- `test_r15_null_timestamp_gives_a_null_bucket`
- `test_r15_week_buckets_start_on_thursday`

### R16 Currency conversion

- `test_r16_as_of_rate_is_the_latest_not_after_at`
- `test_r16_no_applicable_rate_is_a_no_rate_reject`
- `test_r16_null_amount_gives_null`
- `test_r16_rate_at_the_exact_boundary_applies`
- `test_r16_result_column_is_named_after_the_target`
- `test_r16_result_is_rounded_to_two_decimals_half_even`
- `test_r16_same_valid_from_later_rate_wins`
- `test_r16_the_target_currency_has_rate_one`

### R17 Slowly changing dimension

- `test_r17_any_tracked_column_change_starts_a_version`
- `test_r17_changed_key_closes_the_current_version`
- `test_r17_new_changed_and_unchanged_in_one_run`
- `test_r17_new_key_starts_a_version_at_now`
- `test_r17_output_is_sorted_by_key_and_valid_from`
- `test_r17_repeated_keys_are_applied_in_input_order`
- `test_r17_unchanged_key_changes_nothing`

### R18 String normalization

- `test_r18_collapse_spaces_and_nfc`
- `test_r18_null_and_non_str_values_are_untouched`
- `test_r18_operations_apply_in_list_order`
- `test_r18_trim_lower_and_upper`
- `test_r18_trim_removes_only_the_ends`

### R19 Lookup tables

- `test_r19_first_matching_table_row_wins`
- `test_r19_no_match_uses_the_default`
- `test_r19_null_default_gives_null`
- `test_r19_null_value_uses_the_default`
- `test_r19_output_column_is_appended_and_input_kept`
- `test_r19_output_column_must_not_collide`
- `test_r19_unknown_table_step_is_an_issue`

### R20 Explode and split

- `test_r20_explode_counters_reconcile`
- `test_r20_explode_emits_parts_in_order`
- `test_r20_explode_of_a_null_value_is_one_null_row`
- `test_r20_split_drops_extra_parts`
- `test_r20_split_fills_missing_parts_with_null`
- `test_r20_split_new_column_names_must_not_collide`
- `test_r20_split_of_a_null_value_is_all_null`

### R21 Quality checks

- `test_r21_error_rules_reject_with_check_codes_and_counters`
- `test_r21_range_boundaries_are_inclusive`
- `test_r21_regex_rule_rejects_values_outside_the_pattern`
- `test_r21_unique_keeps_the_first_occurrence_in_input_order`
- `test_r21_warn_rules_keep_the_row_and_are_listed`

### R22 Reject threshold

- `test_r22_exceeding_the_threshold_raises_with_the_result`
- `test_r22_no_input_lines_never_divides_by_zero`
- `test_r22_ratio_equal_to_the_threshold_is_allowed`
- `test_r22_rejects_from_every_reader_count_towards_the_ratio`
- `test_r22_the_denominator_is_every_input_data_line`

### R23 Quality report

- `test_r23_an_empty_pipeline_has_an_empty_quality_report`
- `test_r23_quality_counts_each_code_separately`
- `test_r23_quality_maps_steps_to_reject_codes`
- `test_r23_quality_total_sums_over_the_run`
- `test_r23_steps_without_rejects_have_an_empty_dict`

### R24 CSV output options

- `test_r24_date_format_applies_to_date_columns`
- `test_r24_decimal_separator_replaces_the_point`
- `test_r24_default_options_are_minimal_rfc4180`
- `test_r24_delimiter_changes_the_separator_and_the_quoting`
- `test_r24_null_option_is_written_for_null_values`
- `test_r24_quoting_all_quotes_the_header_and_every_field`

### R25 JSON Lines output

- `test_r25_an_empty_stream_writes_an_empty_file`
- `test_r25_columns_choose_and_order_the_keys`
- `test_r25_nest_turns_dotted_columns_into_objects`
- `test_r25_types_null_timestamps_and_compact_separators`

### R26 Partitioned output

- `test_r26_distinct_values_are_written_in_ascending_order`
- `test_r26_null_partition_value_uses_the_placeholder`
- `test_r26_partitions_have_their_own_path_and_drop_the_partition_column`
- `test_r26_timestamp_partition_uses_the_utc_date`

### R27 Top-N summary

- `test_r27_ascending_when_desc_is_false`
- `test_r27_default_n_and_descending_order_come_from_the_task`
- `test_r27_n_larger_than_the_stream_keeps_every_row`
- `test_r27_null_by_values_are_filtered`
- `test_r27_rows_used_equals_rows_out`
- `test_r27_ties_at_the_boundary_follow_input_order`
- `test_r27_top_n_per_group_with_groups_ascending`

### R28 Incremental runs

- `test_r28_first_run_emits_every_row`
- `test_r28_new_rows_above_the_watermark_are_emitted`
- `test_r28_second_run_keeps_only_rows_above_the_watermark`
- `test_r28_the_state_store_is_updated`
- `test_r28_watermark_is_the_maximum_not_the_last_row`
- `test_r28_watermarks_are_stored_per_step`

### R29 Idempotent outputs

- `test_r29_merge_appends_new_rows_in_input_order`
- `test_r29_merge_keeps_rows_whose_key_is_not_in_the_input`
- `test_r29_merge_replaces_existing_rows_in_place`
- `test_r29_merge_run_twice_leaves_the_output_unchanged`
- `test_r29_the_same_pipeline_twice_gives_identical_outputs`

### R30 Late data

- `test_r30_grace_reemits_rows_inside_the_window`
- `test_r30_grace_with_a_merge_writer_corrects_an_earlier_output`
- `test_r30_rows_above_the_watermark_are_new_data`
- `test_r30_the_grace_boundary_is_exclusive`
- `test_r30_the_watermark_advances_to_the_new_maximum`

### R31 Explain

- `test_r31_columns_after_bucket_and_convert`
- `test_r31_columns_after_lookup_split_and_explode`
- `test_r31_columns_after_select_and_rename`
- `test_r31_columns_after_window_dedupe_and_top`
- `test_r31_explain_does_not_read_inputs`
- `test_r31_issues_make_explain_raise_a_pipeline_error`
- `test_r31_one_plan_step_per_step_in_execution_order`
- `test_r31_reader_columns_are_the_schema_in_order`

### R32 Dependency order

- `test_r32_a_cycle_names_the_steps_in_list_order`
- `test_r32_a_cycle_through_a_right_reference`
- `test_r32_default_input_is_the_previous_listed_step`
- `test_r32_ready_steps_run_in_list_order`
- `test_r32_steps_run_in_topological_order`

## Coupling edges

- **R02-R06**: `test_edge_r02_r06_jsonl_defaults_and_extra_keys`
- **R04-R06**: `test_edge_r04_r06_per_file_headers_and_defaults`
- **R01-R04**: `test_edge_r01_r04_glob_with_a_dialect_and_a_bom`
- **R03-R04**: `test_edge_r03_r04_fixed_width_across_files`
- **R02-R04**: `test_edge_r02_r04_jsonl_across_files`
- **R11-R08**: `test_edge_r11_r08_reader_key_then_join`
- **R11-R18**: `test_edge_r11_r18_normalize_then_join`
- **R11-R19**: `test_edge_r11_r19_lookup_then_join`
- **R13-R08**: `test_edge_r13_r08_reader_key_then_dedupe`
- **R16-R05**: `test_edge_r16_r05_formatted_timestamps_and_decimal_separator`
- **R16-R11**: `test_edge_r16_r11_convert_then_join`
- **R17-R28**: `test_edge_r17_r28_incremental_reader_feeds_scd2`
- **R17-R08**: `test_edge_r17_r08_keyed_input_before_scd2`
- **R28-R29**: `test_edge_r28_r29_an_incremental_merge_run_is_idempotent`
- **R28-R30**: `test_edge_r28_r30_grace_extends_the_incremental_reader`
- **R29-R30**: `test_edge_r29_r30_grace_repairs_a_merged_output`
- **R29-R08**: `test_edge_r29_r08_a_keyed_reader_feeds_a_merge_writer`
- **R21-R22**: `test_edge_r21_r22_check_rejects_count_towards_the_threshold`
- **R21-R23**: `test_edge_r21_r23_check_codes_appear_in_the_quality_report`
- **R22-R23**: `test_edge_r22_r23_the_threshold_result_carries_quality`
- **R07-R23**: `test_edge_r07_r23_not_allowed_appears_in_the_quality_report`
- **R08-R23**: `test_edge_r08_r23_null_key_appears_in_the_quality_report`
- **R14-R06**: `test_edge_r14_r06_pivot_after_a_default_column`
- **R14-R31**: `test_edge_r14_r31_explain_includes_the_pivot_step`
- **R31-R06**: `test_edge_r31_r06_explain_reports_columns_filled_by_defaults`
- **R31-R32**: `test_edge_r31_r32_explain_is_in_execution_order`
- **R31-R09**: `test_edge_r31_r09_explain_reports_computed_column_types`
- **R31-R10**: `test_edge_r31_r10_explain_reports_group_columns`
- **R31-R11**: `test_edge_r31_r11_explain_reports_join_columns`
- **R24-R05**: `test_edge_r24_r05_a_written_date_uses_the_date_format`
- **R25-R02**: `test_edge_r25_r02_jsonl_round_trip_with_nesting`
- **R10-R09**: `test_edge_r10_r09_group_by_a_computed_column`
- **R10-R15**: `test_edge_r10_r15_group_by_bucket_start`
- **R26-R15**: `test_edge_r26_r15_partitioned_bucket_output`
- **R26-R24**: `test_edge_r26_r24_partitioned_csv_honours_writer_options`
- **R27-R10**: `test_edge_r27_r10_top_per_group_over_grouped_rows`
- **R07-R18**: `test_edge_r07_r18_allowed_spelling_then_lower`
- **R12-R15**: `test_edge_r12_r15_window_over_bucket_starts`
- **R12-R13**: `test_edge_r12_r13_dedupe_then_window`
- **R20-R21**: `test_edge_r20_r21_explode_then_check`
- **R05-R15**: `test_edge_r05_r15_date_column_and_bucketed_timestamp`
- **R09-R05**: `test_edge_r09_r05_compute_next_to_a_date_column`
- **R26-R25**: `test_edge_r26_r25_partitioned_jsonl_output`
- **R32-R11**: `test_edge_r32_r11_join_before_its_inputs`
- **R32-R16**: `test_edge_r32_r16_rates_declared_after_convert`
- **R32-R19**: `test_edge_r32_r19_table_declared_after_lookup`

## Global invariants

### G1

- `test_g1_empty_field_is_null_for_every_type`
- `test_g1_null_comparisons_are_false`
- `test_g1_null_is_not_a_reject`
- `test_g1_null_is_written_as_an_empty_field`

### G2

- `test_g2_ambiguous_local_time_takes_the_first_occurrence`
- `test_g2_every_written_timestamp_is_utc_z`
- `test_g2_filter_compares_in_utc`
- `test_g2_naive_timestamp_is_read_in_the_zone`
- `test_g2_nonexistent_local_time_is_bad_value`
- `test_g2_offsets_are_converted_to_utc`

### G3

- `test_g3_fresh_pipelines_agree`
- `test_g3_rejects_come_in_input_order`
- `test_g3_row_order_is_input_order`
- `test_g3_same_pipeline_twice_gives_the_same_result`

### G4

- `test_g4_bad_rows_never_stop_the_run`
- `test_g4_every_input_row_is_accounted_for`
- `test_g4_reject_codes_are_from_the_closed_list`
- `test_g4_rejects_name_source_and_line`

### G5

- `test_g5_per_step_identity`
- `test_g5_reader_counters`
- `test_g5_rows_used_of_reshaping_steps`
- `test_g5_rows_used_of_scd2`
- `test_g5_whole_run_identity`
- `test_g5_writer_does_not_drop`
