from streamlit.testing.v1 import AppTest
from copy import deepcopy
from pathlib import Path
import math
app=AppTest.from_file('app.py',default_timeout=60).run()
before=deepcopy(app.session_state['data'])
plan=deepcopy(app.session_state['result']['methods']['MILP'])
log=[str(plan['metrics'])]
app.sidebar.radio[0].set_value('Truck Loading Optimization').run()
log.append(str([(s.label,s.value) for s in app.selectbox]))
for obj,idx,expected in [('Contribution',2,97949.49031666669),('Weight',0,700),('Volume',1,100)]:
    app.selectbox[4].select(obj)
    next(b for b in app.button if b.label=='Optimize Loading').click().run()
    assert not app.error and not app.exception
    table=app.dataframe[-1].value
    log.extend([obj,table.to_string(index=False)])
    assert math.isclose(table.iloc[idx,1],expected)
    assert app.session_state['data']==before
    assert app.session_state['result']['methods']['MILP']==plan
Path('defense/demo-check.txt').write_text('\n'.join(log+['PASS']),encoding='utf8')
print('PASS')
