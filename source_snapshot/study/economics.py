"""Explicit scenario accounting; time saved is not automatically cash saved."""
from math import isfinite


def workflow_cost(execution, accepted_correct, accepted_wrong, fallback_cost,
                  fallback_success, error_loss):
    vals = [execution, accepted_correct, accepted_wrong, fallback_cost, fallback_success, error_loss]
    if not all(isfinite(v) for v in vals) or min(execution, fallback_cost, error_loss) < 0:
        raise ValueError('Invalid scenario')
    if not (0 <= accepted_correct <= 1 and 0 <= accepted_wrong <= 1 and
            accepted_correct + accepted_wrong <= 1 and 0 <= fallback_success <= 1):
        raise ValueError('Invalid rates')
    unresolved = 1 - accepted_correct - accepted_wrong
    # Undetected wrong acceptances are not also charged fallback.
    cost = execution + unresolved*fallback_cost + (accepted_wrong + unresolved*(1-fallback_success))*error_loss
    return {'cost_per_task': cost, 'end_to_end_success': accepted_correct + unresolved*fallback_success}


def roi(volume, baseline_cash_cost, assisted_cash_cost, fixed_investment,
        evaluation_cost, capacity_hours=0.0):
    vals = [volume, baseline_cash_cost, assisted_cash_cost, fixed_investment, evaluation_cost, capacity_hours]
    if not all(isfinite(v) and v >= 0 for v in vals):
        raise ValueError('Inputs must be finite and nonnegative')
    investment = fixed_investment + evaluation_cost
    unit_saving = baseline_cash_cost-assisted_cash_cost
    benefit = volume*unit_saving-investment
    return {'net_cash_benefit': benefit,
            'roi_on_upfront_investment': benefit/investment if investment else None,
            'break_even_volume': investment/unit_saving if unit_saving > 0 else None,
            'capacity_hours_separate': capacity_hours}
