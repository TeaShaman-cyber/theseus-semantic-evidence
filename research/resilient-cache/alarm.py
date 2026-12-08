"""One-sided observed-cost alarm; suspension is not comparative evidence."""
from exposure import Lease

class AlarmLease(Lease):
    def __init__(self,cap,baseline):
        super().__init__(cap)
        if type(baseline) is not int or baseline<=0:raise ValueError('bad baseline')
        self.baseline=baseline
    def observe_cost(self,action,cost):
        if type(cost) is not int or cost<=0:raise ValueError('bad cost')
        if action=='direct' and cost>2*self.baseline:
            self.remaining=0;self.confirm=0
            return True
        return False
