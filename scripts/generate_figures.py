import argparse
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
from narel_planner.core.plan_manager import PlanManager
from narel_planner.paths import config_dir


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--map', type=Path, default=config_dir() / 'maps/simple_map.json')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.map.read_text())
    planner = PlanManager(data, 'kitchen')
    planner.apply({'operations': [{'op': 'append', 'targets': ['living room']}, {'op': 'add_constraint', 'target': 'left corridor'}]})
    action = planner.state.actions[0]
    fig, ax = plt.subplots(figsize=(6, 5))
    centers = {}
    for name, room in planner.environment.rooms.items():
        x,y,w,h = (room[k] for k in ('position_x','position_y','width','height'))
        centers[name] = (x+w/2,y+h/2)
        ax.add_patch(Rectangle((x,y),w,h,facecolor='0.94',edgecolor='0.2',hatch='///' if name in planner.state.avoid else None))
        ax.text(x+w/2,y+h/2+0.35,name,ha='center',fontsize=8)
        for obj in room.get('objects',[]):
            ox,oy,ow,oh=(obj[k] for k in ('position_x','position_y','width','height'))
            ax.add_patch(Rectangle((ox-ow/2,oy-oh/2),ow,oh,facecolor='0.4'))
    route=[centers[n] for n in action.topological_route]
    ax.plot(*zip(*route), 'k--', linewidth=1.5, label='Topological route (not a metric path)')
    g=action.goal_pose
    ax.add_patch(Circle((g['x'],g['y']),planner.environment.margin,fill=False,edgecolor='black'))
    ax.plot(g['x'],g['y'],'k*',markersize=9,label='Generated goal')
    ax.set(xlabel='x (m)',ylabel='y (m)',aspect='equal',title='Semantic planning with a region exclusion')
    ax.autoscale(); ax.legend(loc='upper center',bbox_to_anchor=(0.5,-0.13),fontsize=8)
    fig.tight_layout(); fig.savefig(args.output/'topological_route.png',dpi=180); plt.close(fig)
    summary=json.loads((args.run/'summary.json').read_text())
    values=summary['summary']; fig,ax=plt.subplots(figsize=(6,3))
    ax.bar([v['mode'] for v in values],[v['command_exact_match'] for v in values],color='0.35')
    ax.set_ylim(0,1.05); ax.set_ylabel('Command exact match'); ax.set_title('Oracle replay (not language-model performance)' if summary['backend']=='oracle_replay' else 'Language-model benchmark')
    fig.tight_layout(); fig.savefig(args.output/'command_exact_match.png',dpi=180); plt.close(fig)


if __name__ == '__main__':
    main()
