"""Render the actual candidate mask polygons, preserving guard-ring holes."""
import argparse
from pathlib import Path
import klayout.db as kdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as PlotPath
from matplotlib.patches import PathPatch, Patch


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gds',type=Path)
    parser.add_argument('png',type=Path)
    args=parser.parse_args()
    ly=kdb.Layout();ly.read(str(args.gds));cell=ly.top_cell()
    box=kdb.DBox(0,490,500,609).to_itype(ly.dbu)
    layers=[((21,0),'#bddcf0','Nwell'),((22,0),'#79b677','Active'),((30,0),'#d15a4f','Poly'),
            ((34,0),'#c9b551','M1'),((36,0),'#156a42','M2'),((42,0),'#59a0c5','M3'),
            ((46,0),'#db9944','M4'),((81,0),'#9656b3','M5')]
    fig,ax=plt.subplots(figsize=(15,5))
    for pair,color,name in layers:
        reg=kdb.Region(cell.begin_shapes_rec_touching(ly.layer(*pair),box))&kdb.Region(box)
        for poly in reg.merged().each():
            vertices=[];codes=[]
            contours=[list(poly.each_point_hull())]+[list(poly.each_point_hole(i)) for i in range(poly.holes())]
            for contour in contours:
                points=[(p.x*ly.dbu,p.y*ly.dbu) for p in contour]
                vertices.extend(points+[points[0]])
                codes.extend([PlotPath.MOVETO]+[PlotPath.LINETO]*(len(points)-1)+[PlotPath.CLOSEPOLY])
            ax.add_patch(PathPatch(PlotPath(vertices,codes),facecolor=color,edgecolor=color,lw=.2,alpha=.8))
    for name,x in [('RFP',152.5),('RFN',252.5),('VOUT',352.5)]:
        ax.text(x,606,name,ha='center',fontsize=10)
        ax.text(x,494,name+'_CORE',ha='center',fontsize=9)
    ax.set(xlim=(0,500),ylim=(490,610),xlabel='Local x (um)',ylabel='Local y (um)',
           title='D05 physical review candidate: secondary ESD cells, M5 signal links and M2 supply links')
    ax.set_aspect('equal')
    ax.legend(handles=[Patch(color=color,label=name) for _,color,name in layers],loc='upper left',bbox_to_anchor=(1,1))
    fig.tight_layout();fig.savefig(args.png,dpi=150)


if __name__=='__main__':
    main()
