# D2 coverage map

Every entry maps a requirement, a coupling edge or a global invariant of `domains/d2_interpreter`
to the hidden acceptance tests that exercise it. Generated from the collected suite with all 32
requirements and all five invariants selected; the same suite is collected for every random task
configuration and the markers (`reqs`, `absent`, `inv`) deselect tests that do not apply.

A requirement row lists its dedicated tests (`test_rNN_*`). Coupled behaviour is covered by the
edge tests in the second table; errors and positions that are shared by several requirements are
covered by the tests in the invariant table and by the tests named after the other requirement.

## Core

Core behaviour (no requirement or invariant marker):

- `test_empty_source_is_a_program`
- `test_line_comments_are_ignored`
- `test_underscores_in_int_literals`
- `test_double_underscore_is_not_a_literal`
- `test_leading_underscore_is_an_identifier`
- `test_statement_separators`
- `test_newlines_inside_brackets_do_not_end_a_statement`
- `test_newline_before_else_does_not_end_the_if`
- `test_line_and_column_positions`
- `test_operator_precedence`
- `test_operators_are_left_associative`
- `test_unary_minus_binds_to_the_postfix_expression`
- `test_comparisons_do_not_chain`
- `test_comparison_operators_on_ints`
- `test_print_forms`
- `test_print_lists_arguments_in_order`
- `test_print_returns_no_value`
- `test_runresult_value_is_the_last_expression_statement`
- `test_runresult_value_is_none_after_a_declaration`
- `test_int_and_bool_python_values`
- `test_block_value_is_its_last_expression_statement`
- `test_inner_declaration_is_not_visible_outside`
- `test_assignment_changes_the_nearest_declaration`
- `test_undefined_names_are_static`
- `test_redeclaration_in_the_same_scope`
- `test_if_expression_picks_a_branch`
- `test_else_if_chain`
- `test_if_without_else_has_no_value_when_false`
- `test_if_condition_must_be_bool`
- `test_division_and_remainder_follow_the_sampled_rule`
- `test_division_by_zero_is_at_the_operator`
- `test_static_error_prevents_execution`
- `test_runtime_error_keeps_earlier_output`
- `test_syntax_error_position`
- `test_check_of_a_valid_program_is_empty`
- `test_int_literals_and_their_bounds`
- `test_no_value_after_earlier_output`
- `test_edge_core_blocks_and_arithmetic`
- `test_r25_canonical_layout_of_operators_and_commas`
- `test_r25_statements_are_on_their_own_lines`
- `test_r25_blocks_are_indented_four_spaces`
- `test_r25_formatting_is_idempotent`
- `test_r25_formatted_program_behaves_like_the_original`
- `test_r25_comments_are_kept`
- `test_r25_a_source_with_a_syntax_error_is_returned_unchanged`

## Requirements

### R01 Strings

- `test_r01_escapes`
- `test_r01_invalid_escapes_are_syntax`
- `test_r01_len_counts_code_points`
- `test_r01_indexing`
- `test_r01_index_out_of_range_is_index_at_the_bracket`
- `test_r01_concatenation_and_type_mismatch`
- `test_r01_comparisons_by_code_points`
- `test_r01_python_value_and_top_level_print`

### R02 Decimal numbers

- `test_r02_literal_scale_and_printed_form`
- `test_r02_addition_and_subtraction_scale`
- `test_r02_multiplication_scale_is_the_sum`
- `test_r02_division_of_decimals_is_not_allowed`
- `test_r02_mixing_int_and_dec_follows_the_rule`
- `test_r02_comparisons_use_numeric_values`
- `test_r02_decimal_inside_a_list_is_printed_with_its_scale`

### R03 Block comments

- `test_r03_inline_block_comment`
- `test_r03_multiline_block_comment`
- `test_r03_nesting_follows_the_constant`
- `test_r03_unterminated_comment_is_syntax_at_its_start`
- `test_r03_comment_between_any_tokens`
- `test_r03_comment_content_is_ignored`

### R04 String interpolation

- `test_r04_interpolates_the_top_level_printed_form`
- `test_r04_nested_strings_with_their_own_interpolation`
- `test_r04_dollar_without_brace_is_literal`
- `test_r04_escaped_dollar_is_literal`
- `test_r04_unterminated_interpolation_is_syntax_at_the_opening_quote`
- `test_r04_error_inside_the_expression_keeps_its_position`
- `test_r04_expression_may_be_any_expression`
- `test_r04_interpolated_string_is_a_string_value`

### R05 Logical operators

- `test_r05_and_or_truth_tables`
- `test_r05_and_binds_tighter_than_or`
- `test_r05_not_precedence`
- `test_r05_and_short_circuits`
- `test_r05_or_short_circuits`
- `test_r05_right_operand_is_evaluated_when_it_decides`
- `test_r05_operands_must_be_bool`
- `test_r05_result_is_a_python_bool`

### R06 Lists

- `test_r06_literal_and_printed_form`
- `test_r06_len`
- `test_r06_indexing_from_zero`
- `test_r06_index_out_of_range_is_index_at_the_bracket`
- `test_r06_negative_index_follows_the_constant`
- `test_r06_slices_are_half_open_and_clamped`
- `test_r06_concatenation_and_equality`
- `test_r06_push_returns_a_new_list`

### R07 Records

- `test_r07_literal_and_printed_form`
- `test_r07_field_access`
- `test_r07_missing_field_is_field_at_the_name`
- `test_r07_duplicate_field_is_static_redeclared`
- `test_r07_with_copies_and_appends_at_the_end`
- `test_r07_equality_ignores_field_order`
- `test_r07_fields_keep_insertion_order`
- `test_r07_nested_records_print_nested`

### R08 Nil and optional access

- `test_r08_nil_literal_and_python_value`
- `test_r08_null_coalescing`
- `test_r08_null_coalescing_is_lazy`
- `test_r08_optional_field_access`
- `test_r08_plain_access_on_nil_is_nil_access`
- `test_r08_index_on_nil_is_nil_access`
- `test_r08_no_value_is_not_nil`
- `test_r08_nil_compared_with_other_types_is_a_type_mismatch`

### R09 Static types

- `test_r09_declared_type_mismatch_is_static`
- `test_r09_operator_on_statically_known_types`
- `test_r09_if_condition_is_checked_statically`
- `test_r09_assigned_value_is_checked_against_the_declared_type`
- `test_r09_inference_flows_through_variables`
- `test_r09_valid_annotations_do_not_change_behaviour`

### R10 Generic collection types

- `test_r10_list_annotation_accepts_matching_elements`
- `test_r10_mixed_elements_are_a_static_mismatch`
- `test_r10_the_first_offending_element_is_reported`
- `test_r10_nested_list_types`
- `test_r10_nested_string_lists`
- `test_r10_record_annotation_requires_uniform_fields`
- `test_r10_plain_list_annotation_has_no_element_constraint`
- `test_r10_mismatch_is_static_and_prevents_the_run`

### R11 Loops

- `test_r11_while_counts_and_prints`
- `test_r11_break_and_continue_affect_the_innermost_loop`
- `test_r11_break_and_continue_outside_a_loop_are_syntax`
- `test_r11_a_loop_is_a_statement_with_no_value`
- `test_r11_while_condition_must_be_bool`
- `test_r11_for_iterates_list_elements`
- `test_r11_for_iterates_string_characters`
- `test_r11_for_requires_a_list_or_string`

### R12 Pattern matching

- `test_r12_literal_patterns_first_match_wins`
- `test_r12_wildcard_and_binding_patterns`
- `test_r12_no_match_is_at_the_match_keyword`
- `test_r12_non_exhaustive_uses_the_sampled_severity`
- `test_r12_non_exhaustive_requires_a_catch_all_last_arm`
- `test_r12_bindings_are_scoped_to_their_arm`
- `test_r12_the_value_is_the_arms_value`
- `test_r12_arms_may_be_separated_by_newlines`

### R13 Functions

- `test_r13_declaration_body_value_and_call`
- `test_r13_named_arguments_after_positional`
- `test_r13_defaults_are_evaluated_per_call_after_explicit_args`
- `test_r13_arity_errors_are_at_the_calls_parenthesis`
- `test_r13_early_and_bare_return`
- `test_r13_return_outside_a_function_is_syntax`
- `test_r13_recursion_sees_its_own_name`
- `test_r13_printed_form_and_value_of_a_function`

### R14 Closures

- `test_r14_capture_by_reference_sees_later_assignments`
- `test_r14_assignment_inside_a_function_changes_the_captured_variable`
- `test_r14_shadowing_follows_the_sampled_rule`
- `test_r14_returned_closures_keep_their_captured_scope`

### R15 Lambdas and higher-order functions

- `test_r15_lambdas_are_values_with_printed_form_fn`
- `test_r15_map`
- `test_r15_filter`
- `test_r15_reduce_is_a_left_fold`
- `test_r15_functions_can_be_stored_and_passed`

### R16 Exceptions

- `test_r16_raise_and_catch_a_user_code`
- `test_r16_caught_record_fields_and_their_positions`
- `test_r16_try_without_an_error_keeps_the_first_block_value`
- `test_r16_raise_requires_a_valid_code_string`
- `test_r16_uncaught_user_error_ends_the_run_with_its_code`
- `test_r16_lambda_stack_frames_use_the_fn_name`
- `test_r16_rethrow_from_a_catch_block`
- `test_r16_limit_codes_are_not_catchable`

### R17 Immutability

- `test_r17_assigning_to_a_let_is_immutable_at_the_target`
- `test_r17_var_is_assignable`
- `test_r17_immutable_is_static_and_prevents_the_run`
- `test_r17_a_let_is_readable_and_immutable_in_nested_blocks`
- `test_r17_annotations_are_allowed_on_var`
- `test_r17_assignment_to_a_captured_let_is_immutable`

### R18 String functions

- `test_r18_upper_and_lower_are_unicode_aware`
- `test_r18_trim_removes_spaces_tabs_and_newlines`
- `test_r18_split_and_empty_separator`
- `test_r18_join`
- `test_r18_replace_all_non_overlapping_occurrences`
- `test_r18_wrong_argument_types_are_type_mismatch`

### R19 Math functions

- `test_r19_min_max_abs_on_int`
- `test_r19_pow_and_its_argument_rule`
- `test_r19_pow_and_abs_overflow`
- `test_r19_round_uses_the_sampled_rule_on_ties`
- `test_r19_round_places_must_be_non_negative`
- `test_r19_min_max_abs_on_dec`
- `test_r19_wrong_argument_types_are_type_mismatch`

### R20 Dates

- `test_r20_literal_value_and_printed_form`
- `test_r20_invalid_dates_are_syntax_at_the_literal`
- `test_r20_add_days`
- `test_r20_diff_days_is_a_minus_b`
- `test_r20_weekday_is_iso`
- `test_r20_comparisons`
- `test_r20_leap_years`

### R21 Number formatting

- `test_r21_thousands_separator_and_places`
- `test_r21_rounding_uses_the_sampled_rule`
- `test_r21_negative_numbers_get_a_leading_minus`
- `test_r21_zero_places_and_int_inputs`
- `test_r21_formatting_keeps_the_exact_number_of_places`

### R22 Sorting

- `test_r22_sort_numbers_ascending_and_returns_a_new_list`
- `test_r22_sort_does_not_change_the_input_list`
- `test_r22_sort_negative_numbers_and_duplicates`
- `test_r22_empty_and_single_element_lists`
- `test_r22_sort_is_stable_with_a_key`
- `test_r22_sort_strings_by_code_points_and_mixed_is_an_error`
- `test_r22_sort_dates`
- `test_r22_sort_decimals`

### R23 Imports

- `test_r23_import_with_visibility_binds_only_exported_names`
- `test_r23_a_module_runs_once_per_run`
- `test_r23_unknown_module_is_static_import_at_the_string`
- `test_r23_a_cycle_is_import_cycle_at_the_closing_import`
- `test_r23_diagnostics_inside_a_module_carry_its_file_name`
- `test_r23_an_imported_pub_function_is_callable`

### R24 Visibility

- `test_r24_only_pub_names_are_imported`
- `test_r24_private_access_is_undefined`
- `test_r24_a_module_may_use_its_own_private_names`
- `test_r24_pub_function_is_exported`
- `test_r24_private_function_is_not_imported`
- `test_r24_private_name_stays_undefined_after_a_public_import`

### R25 Formatter

- `test_r25_canonical_layout_of_operators_and_commas`
- `test_r25_statements_are_on_their_own_lines`
- `test_r25_blocks_are_indented_four_spaces`
- `test_r25_formatting_is_idempotent`
- `test_r25_formatted_program_behaves_like_the_original`
- `test_r25_comments_are_kept`
- `test_r25_a_source_with_a_syntax_error_is_returned_unchanged`

### R26 Error recovery

- `test_r26_several_syntax_errors_are_reported`
- `test_r26_each_syntax_error_is_at_its_own_position`
- `test_r26_syntax_errors_are_capped_by_max_errors`
- `test_r26_static_syntax_errors_block_the_run`

### R27 Warnings

- `test_r27_unused_var_is_warned_at_the_declaration`
- `test_r27_names_starting_with_an_underscore_are_exempt`
- `test_r27_a_read_variable_has_no_warning`
- `test_r27_unreachable_statement_after_return`
- `test_r27_unreachable_statement_after_break_and_continue`
- `test_r27_warnings_do_not_block_the_run`
- `test_r27_diagnostics_are_sorted_with_a_runtime_error`

### R28 Tracing

- `test_r28_call_and_return_lines_use_printed_forms`
- `test_r28_nested_calls_are_recorded_in_execution_order`
- `test_r28_trace_is_empty_without_trace_true`
- `test_r28_builtin_functions_are_not_traced`
- `test_r28_a_lambda_is_named_fn_in_the_trace`
- `test_r28_a_call_with_no_value_has_no_arrow`
- `test_r28_a_call_ended_by_an_error_has_no_return_line`
- `test_r28_arguments_use_nested_printed_forms`

### R29 Constant folding checks

- `test_r29_static_div_zero_is_at_the_operator`
- `test_r29_static_remainder_by_zero_is_at_the_operator`
- `test_r29_static_overflow_is_at_the_operator`
- `test_r29_non_constant_expressions_are_not_reported_statically`
- `test_r29_a_constant_subexpression_is_folded`
- `test_r29_a_static_fold_error_blocks_the_run`

### R30 Host functions

- `test_r30_int_conversion_both_ways`
- `test_r30_bool_conversion_both_ways`
- `test_r30_string_conversion_both_ways`
- `test_r30_list_conversion_both_ways`
- `test_r30_arity_error_is_at_the_call`
- `test_r30_wrong_argument_type_is_a_type_mismatch`
- `test_r30_a_host_exception_becomes_host_error`
- `test_r30_a_wrong_result_type_is_a_host_error`

### R31 Inputs

- `test_r31_int_and_bool_inputs`
- `test_r31_string_input`
- `test_r31_decimal_input`
- `test_r31_list_input`
- `test_r31_record_input`
- `test_r31_date_input`
- `test_r31_a_disallowed_input_type_is_an_input_diagnostic`
- `test_r31_assigning_to_an_input_is_immutable`

### R32 Assertions

- `test_r32_a_passing_assertion_is_silent`
- `test_r32_a_failed_assertion_is_at_the_keyword_with_its_message`
- `test_r32_the_message_is_exactly_the_given_text`
- `test_r32_a_failed_assertion_follows_the_sampled_mode`
- `test_r32_condition_must_be_a_bool`
- `test_r32_an_assertion_inside_a_function_follows_the_mode`

## Coupling edges

- **R01-R04**: `test_edge_r01_r04_interpolation_uses_the_string_printed_form`
- **R04-R25**: `test_edge_r04_r25_interpolation_is_formatted_like_code`
- **R03-R25**: `test_edge_r03_r25_block_comments_are_kept`
- **R01-R25**: `test_edge_r01_r25_formatted_program_preserves_strings`
- **R01-R06**: `test_edge_r01_r06_strings_inside_lists_are_printed_quoted`
- **R01-R07**: `test_edge_r01_r07_strings_inside_records_are_printed_quoted`
- **R01-R18**: `test_edge_r01_r18_string_functions_work_on_code_points`
- **R09-R06**: `test_edge_r09_r06_list_type_is_not_a_bool`
- **R09-R07**: `test_edge_r09_r07_record_type_is_not_a_bool`
- **R09-R08**: `test_edge_r09_r08_nil_type`
- **R09-R10**: `test_edge_r09_r10_generic_list_is_not_a_bool`
- **R09-R13**: `test_edge_r09_r13_static_mismatch_inside_a_function`
- **R09-R15**: `test_edge_r09_r15_static_mismatch_inside_a_lambda`
- **R09-R30**: `test_edge_r09_r30_a_host_result_fits_an_annotation`
- **R09-R31**: `test_edge_r09_r31_an_annotated_input_keeps_its_type`
- **R09-R29**: `test_edge_r09_r29_static_folding_with_annotations`
- **R09-R02**: `test_edge_r09_r02_int_is_not_a_dec`
- **R09-R20**: `test_edge_r09_r20_date_annotations`
- **R09-R12**: `test_edge_r09_r12_static_mismatch_inside_a_match_arm`
- **R12-R06**: `test_edge_r12_r06_list_patterns`
- **R12-R07**: `test_edge_r12_r07_record_patterns`
- **R12-R08**: `test_edge_r12_r08_nil_pattern`
- **R14-R11**: `test_edge_r14_r11_the_for_variable_is_fresh_per_iteration`
- **R14-R17**: `test_edge_r14_r17_assignment_through_a_closure_to_a_var`
- **R13-R14**: `test_edge_r13_r14_a_function_sees_later_assignments`
- **R15-R14**: `test_edge_r15_r14_a_lambda_captures_by_reference`
- **R16-R23**: `test_edge_r16_r23_an_error_in_an_imported_module_is_caught`
- **R16-R28**: `test_edge_r16_r28_trace_records_the_call_that_raised`
- **R16-R13**: `test_edge_r16_r13_uncaught_message_lists_frames_innermost_first`
- **R16-R11**: `test_edge_r16_r11_errors_can_be_caught_inside_a_loop`
- **R02-R19**: `test_edge_r02_r19_math_on_decimals`
- **R02-R21**: `test_edge_r02_r21_formatting_decimals`
- **R19-R21**: `test_edge_r19_r21_rounding_then_formatting`
- **R22-R15**: `test_edge_r22_r15_sort_with_a_lambda_key`
- **R22-R20**: `test_edge_r22_r20_sorting_dates`
- **R06-R15**: `test_edge_r06_r15_higher_order_functions_over_lists`
- **R06-R11**: `test_edge_r06_r11_for_over_a_list_with_break`
- **R23-R24**: `test_edge_r23_r24_a_module_uses_private_names_and_exports_public_ones`
- **R23-R27**: `test_edge_r23_r27_warnings_in_a_module_carry_its_file`
- **R24-R27**: `test_edge_r24_r27_a_private_unused_declaration_warns`
- **R26-R27**: `test_edge_r26_r27_error_recovery_keeps_warnings`
- **R11-R27**: `test_edge_r11_r27_unreachable_after_break`
- **R13-R27**: `test_edge_r13_r27_unreachable_after_return`
- **R05-R08**: `test_edge_r05_r08_coalescing_with_or`
- **R13-R28**: `test_edge_r13_r28_trace_of_call_and_return`
- **R15-R28**: `test_edge_r15_r28_calls_of_lambda_values_appear_in_the_trace`
- **R17-R31**: `test_edge_r17_r31_assigning_to_an_input_is_immutable`
- **R17-R11**: `test_edge_r17_r11_a_let_loop_counter_is_immutable`
- **R26-R25**: `test_edge_r26_r25_the_formatter_returns_an_erroring_source_unchanged`
- **R32-R27**: `test_edge_r32_r27_a_failed_assertion_and_a_warning_coexist`
- **R29-R27**: `test_edge_r29_r27_a_static_fold_error_and_a_warning_coexist`
- **R30-R31**: `test_edge_r30_r31_a_host_function_receives_an_input`
- **R28-R30** (spec statement, not a graph edge): `test_edge_r28_r30_host_calls_are_not_traced`

## Global invariants

### G1

- `test_g1_garbage_never_raises`
- `test_g1_check_never_raises`
- `test_g1_unterminated_string_is_syntax`
- `test_g1_unterminated_block_comment_is_syntax`
- `test_g1_very_long_line_never_raises`

### G2

- `test_g2_same_call_same_result_on_one_interpreter`
- `test_g2_fresh_interpreters_agree`
- `test_g2_diagnostics_sorted_by_position`
- `test_g2_runtime_error_deterministic_across_interpreters`

### G3

- `test_g3_addition_overflow`
- `test_g3_subtraction_and_unary_minus_overflow`
- `test_g3_multiplication_overflow`
- `test_g3_division_overflow`
- `test_g3_literal_out_of_range_is_static`
- `test_r19_pow_and_abs_overflow`

### G4

- `test_g4_statements_run_in_order`
- `test_g4_error_in_the_left_operand_prevents_the_right`
- `test_g4_error_in_the_first_call_argument_prevents_later_arguments`
- `test_g4_short_circuit_skips_the_right_operand`
- `test_g4_error_in_the_first_list_element_prevents_later_elements`

### G5

- `test_g5_deeply_nested_parentheses_work`
- `test_g5_very_deep_nesting_never_crashes`
- `test_g5_step_limit_stops_an_infinite_loop`
- `test_g5_deep_recursion_hits_the_depth_limit`
- `test_r16_limit_codes_are_not_catchable`
