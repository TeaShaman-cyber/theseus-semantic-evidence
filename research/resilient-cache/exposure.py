"""Experimental use-count lease for one historical performance rule."""
from dataclasses import asdict
from racing import Probe

class Lease:
    def __init__(self,cap,cooldown=2):
        if type(cap) is not int or cap<1 or type(cooldown) is not int or cooldown<1:
            raise ValueError('invalid lease')
        self.cap=cap;self.remaining=cap;self.cooldown=cooldown
        self.wait=0;self.confirm=0;self.due=False;self.history=[]

    def choose(self,known):
        if self.due:raise ValueError('review pending')
        if not known:return 'journal'
        if self.remaining:
            self.remaining-=1
            return 'direct'
        if self.wait:
            self.wait-=1
            return 'journal'
        self.due=True
        return 'journal'

    def cancel(self):
        if not self.due:raise ValueError('no pending review')
        self.due=False;self.confirm=0

    def review(self,incumbent,probe):
        if (not self.due or type(incumbent) is not int or incumbent<=0
            or type(probe.cost) is not int or probe.cost<=0
            or type(probe.complete) is not bool or type(probe.queries) is not int
            or not 0<=probe.queries<=256 or (probe.complete and probe.queries!=256)
            or (not probe.complete and 100*probe.cost<=85*incumbent)):
            raise ValueError('invalid review')
        good=probe.complete and 100*probe.cost<=85*incumbent
        self.confirm=self.confirm+1 if good else 0
        if self.confirm==2:
            self.remaining=self.cap;self.confirm=0
        elif not good:self.wait=self.cooldown
        self.history.append(dict(incumbent=incumbent,probe=asdict(probe),
                                 eligible=good,remaining=self.remaining,
                                 confirm=self.confirm,wait=self.wait))
        self.due=False
