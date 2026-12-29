"""Optional, episode-local feedback for an interrupted brew in a one-mug task.

Use only recorded actions, failures and current inventory. A successful toggle
or drink ends the intervention, but is never evidence for scoring the task.
"""
import re


TASK = 'Consume coffee from a mug, then wash and store the mug'
COFFEE_TASKS = (TASK, 'Prepare a mug of coffee, drink it, then wash and store the mug.')


class BrewGuard:
    def __init__(self):
        self.drank = False
        self.awaiting_wash = False
        self.brew_pending = False
        self.placement_failed_visibility = False

    def observe(self, action, target, success, error):
        action = getattr(action, 'value', action)
        if self.drank:
            return
        if (action, target) == ('drink', 'Mug') and success is True:
            self.drank = True
            self.awaiting_wash = self.brew_pending = False
        elif (action, target) == ('toggle_on', 'CoffeeMachine'):
            if success is True:
                self.awaiting_wash = self.brew_pending = False
            elif success is False and re.fullmatch(
                    r'Cannot toggle CoffeeMachine_\w+ as the mug is dirty\.', error or ''):
                self.awaiting_wash = True
                self.brew_pending = False
        elif (action, target) == ('clean', 'Mug') and success is True and self.awaiting_wash:
            self.awaiting_wash = False
            self.brew_pending = True
        # A visibility error is evidence about the view at that decision only.
        if target == 'CoffeeMachine' and action in ('put', 'find', 'toggle_on'):
            self.placement_failed_visibility = bool(action == 'put' and success is False and
                re.fullmatch(r'Cannot PUT in CoffeeMachine_\w+ as it is not visible\.', error or ''))

    def rejection(self, task, action, target, state):
        if (task not in COFFEE_TASKS or not self.brew_pending or self.drank
                or getattr(action, 'value', action) != 'put'
                or target not in ('Cabinet', 'Drawer', 'Fridge')
                or state.get('inventory_known') is not True
                or state.get('hand_available') is not False
                or [item.get('object_type') for item in state.get('held_objects', [])] != ['Mug']):
            return None
        reason = ('Mug storage rejected. The machine rejected a dirty mug. '
                  'The mug was washed, but brewing has not resumed and no successful '
                  'DRINK Mug was recorded.')
        if self.placement_failed_visibility:
            reason += ' The last placement at the coffee machine failed because it was out of view.'
        return reason + ' No action was executed. Choose another action.'
