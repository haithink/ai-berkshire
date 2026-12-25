import sys
from report import generate,Tape
from bridge import publish
from verify import tests
if __name__=='__main__':
    tests()
    year,cap=map(int,sys.argv[1:3]) if len(sys.argv)>2 else (2013,1000000)
    root=generate(Tape(),year,cap)
    publish(root)
