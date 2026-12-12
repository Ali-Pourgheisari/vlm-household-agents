"""Preserve parser rejection reasons without changing action choices or budgets."""


def make_parser_feedback(reason, action_name, object_name):
    """Keep the original reason, plus general recovery guidance, for the next turn."""
    action = action_name if action_name is not None else '<missing>'
    target = object_name if object_name is not None else '<missing>'
    return (
        f'Parser rejected your response: {reason}. '
        f'Attempted action: {action}; object: {target}. '
        'Use an allowed action and an exact object name from AVAILABLE OBJECTS. '
        'Return the required Action: ACTION OBJECT line. '
        'The attempted action was not executed.'
    )


def apply_parser_feedback(player, message):
    """Update the existing failed-step error, preserving its identity and count."""
    error = player.scenario.step_error
    if error is None or player.plan.steps[-1].action_success is not False:
        raise RuntimeError('Parser rejection must remain an official failed decision')
    if not any(item is error for item in player.scenario.plan_errors):
        raise RuntimeError('Parser rejection must already have a recorded step error')
    error.error_msg = message
