"""Isolated Phase 2 fixture-context math; inactive rows cannot hide adjustments."""
from math import exp, isfinite

_FIELDS = ('attack_injury_adjustment','defence_injury_adjustment','goalkeeper_adjustment',
           'manager_change_adjustment','rest_days_adjustment','lineup_confidence_adjustment',
           'penalty_taker_adjustment')


def effect(row):
    if row is None:
        return 0.,0.,0.
    if type(row['override_active']) is not bool or not all(type(row[k]) in (int,float) and isfinite(row[k]) for k in _FIELDS):
        raise ValueError('invalid news inputs')
    if not row['override_active']:
        if sum(abs(row[k]) for k in _FIELDS)>1e-12: raise ValueError('inactive but nonneutral')
        return 0.,0.,0.
    attack, defence, keeper, manager, rest, lineup, penalty = (row[k] for k in _FIELDS)
    net = manager+rest+lineup
    return attack+net,defence+keeper-net,penalty


def project(home, away):
    ha,hd,hp=effect(home)
    aa,ad,ap=effect(away)
    result={}
    for side,act,deff,pen,op_def in (('home',ha,hd,hp,ad),('away',aa,ad,ap,hd)):
        log=act+op_def
        result.update({side+'_attack_context_delta':act,side+'_defence_context_delta':deff,
                       side+'_penalty_taker_context_delta':pen,'context_'+side+'_log_adjustment':log,
                       'context_'+side+'_multiplier':exp(log),'context_'+side+'_penalty_multiplier':exp(log+pen)})
    return result
