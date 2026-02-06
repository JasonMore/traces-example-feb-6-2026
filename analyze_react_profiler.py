#!/usr/bin/env python3
"""
React Profiler Analysis - Component Rendering Performance
Analyzes React re-renders, component timings, and render causes during scrolling
"""

import json
from pathlib import Path
from collections import defaultdict, Counter
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class ComponentRender:
    """Individual component render information"""
    fiber_id: int
    name: str
    actual_duration: float
    base_duration: float
    timestamp: float
    reason: str = 'unknown'

@dataclass
class CommitInfo:
    """React commit (render cycle) information"""
    commit_id: int
    timestamp: float
    duration: float
    components_rendered: int
    priority: str = 'unknown'
    
def parse_react_profiler(filepath: str):
    """Parse React DevTools Profiler JSON export"""
    print(f"\n{'='*80}")
    print(f"📊 Analyzing: {Path(filepath).name}")
    print(f"{'='*80}")
    
    with open(filepath, 'r') as f:
        data = json.load(f)
    
    version = data.get('version', 'unknown')
    print(f"\nReact Profiler Version: {version}")
    
    # Get profiling data
    data_for_roots = data.get('dataForRoots', [])
    if not data_for_roots:
        print("⚠️  No profiling data found")
        return None
    
    root_data = data_for_roots[0]  # Usually just one root
    
    # Extract commits
    commit_data = root_data.get('commitData', [])
    fiber_data = root_data.get('fiberLocations', {})
    fiber_tree = root_data.get('operations', [])
    
    print(f"\n📦 Data Overview:")
    print(f"  Total commits: {len(commit_data)}")
    print(f"  Fiber locations: {len(fiber_data)}")
    
    # Analyze commits
    commits = []
    component_renders = defaultdict(list)
    all_durations = []
    reasons_for_render = Counter()
    component_names = {}
    
    for idx, commit in enumerate(commit_data):
        duration = commit.get('duration', 0)
        timestamp = commit.get('timestamp', 0)
        priority = commit.get('priorityLevel', 'unknown')
        
        # Get fiber changes
        fiber_actual_durations = commit.get('fiberActualDurations', [])
        fiber_self_durations = commit.get('fiberSelfDurations', [])
        change_descriptions = commit.get('changeDescriptions', [])
        
        commit_info = CommitInfo(
            commit_id=idx,
            timestamp=timestamp,
            duration=duration,
            components_rendered=len(fiber_actual_durations),
            priority=priority
        )
        commits.append(commit_info)
        all_durations.append(duration)
        
        # Track component-level renders
        for fiber_idx, actual_duration in fiber_actual_durations:
            # Get component info from fiber locations
            fiber_info = fiber_data.get(str(fiber_idx), {})
            display_name = fiber_info.get('displayName', f'Component_{fiber_idx}')
            
            component_names[fiber_idx] = display_name
            
            # Find why it rendered
            reason = 'unknown'
            for change_fiber_id, change_info in change_descriptions or []:
                if change_fiber_id == fiber_idx:
                    if change_info.get('isFirstMount'):
                        reason = 'first_mount'
                    elif change_info.get('didHooksChange'):
                        reason = 'hooks_changed'
                    elif change_info.get('props'):
                        reason = 'props_changed'
                    elif change_info.get('state') is not None:
                        reason = 'state_changed'
                    elif change_info.get('context'):
                        reason = 'context_changed'
                    else:
                        reason = 'parent_rendered'
                    break
            
            reasons_for_render[reason] += 1
            
            component_renders[display_name].append(ComponentRender(
                fiber_id=fiber_idx,
                name=display_name,
                actual_duration=actual_duration,
                base_duration=0,  # Would need to look up
                timestamp=timestamp,
                reason=reason
            ))
    
    # Calculate statistics
    total_commits = len(commits)
    total_duration = sum(c.duration for c in commits)
    avg_commit_duration = total_duration / total_commits if total_commits else 0
    
    print(f"\n⏱️  Commit Timing:")
    print(f"  Total commits: {total_commits}")
    print(f"  Total render time: {total_duration:.2f}ms")
    print(f"  Average commit: {avg_commit_duration:.2f}ms")
    
    if all_durations:
        all_durations.sort()
        p50 = all_durations[len(all_durations)//2]
        p95 = all_durations[int(len(all_durations)*0.95)]
        p99 = all_durations[int(len(all_durations)*0.99)]
        max_dur = max(all_durations)
        
        print(f"  P50: {p50:.2f}ms")
        print(f"  P95: {p95:.2f}ms")
        print(f"  P99: {p99:.2f}ms")
        print(f"  Max: {max_dur:.2f}ms")
    
    # Find expensive commits (>16ms)
    expensive_commits = [c for c in commits if c.duration > 16]
    print(f"\n⚠️  Expensive commits (>16ms): {len(expensive_commits)} ({len(expensive_commits)/total_commits*100:.1f}%)")
    
    # Component statistics
    print(f"\n🧩 Component Analysis:")
    print(f"  Unique components: {len(component_renders)}")
    print(f"  Total component renders: {sum(len(renders) for renders in component_renders.values())}")
    
    # Find most frequently rendered components
    render_counts = {name: len(renders) for name, renders in component_renders.items()}
    top_rendered = sorted(render_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    
    print(f"\n🔄 Most Frequently Rendered Components:")
    for name, count in top_rendered:
        avg_duration = sum(r.actual_duration for r in component_renders[name]) / count
        total_time = sum(r.actual_duration for r in component_renders[name])
        print(f"  {name[:50]:<50} {count:>5}x  avg:{avg_duration:>6.2f}ms  total:{total_time:>8.2f}ms")
    
    # Find most expensive components by total time
    component_total_times = {
        name: sum(r.actual_duration for r in renders)
        for name, renders in component_renders.items()
    }
    top_expensive = sorted(component_total_times.items(), key=lambda x: x[1], reverse=True)[:10]
    
    print(f"\n💰 Most Expensive Components (by total time):")
    for name, total_time in top_expensive:
        count = len(component_renders[name])
        avg_duration = total_time / count
        print(f"  {name[:50]:<50} total:{total_time:>8.2f}ms  ({count}x @ {avg_duration:.2f}ms avg)")
    
    # Find components with longest individual renders
    all_individual_renders = []
    for name, renders in component_renders.items():
        for render in renders:
            all_individual_renders.append((name, render.actual_duration))
    
    all_individual_renders.sort(key=lambda x: x[1], reverse=True)
    
    print(f"\n🐌 Slowest Individual Renders:")
    for name, duration in all_individual_renders[:10]:
        print(f"  {name[:50]:<50} {duration:>8.2f}ms")
    
    # Render reasons
    print(f"\n🔍 Why Components Rendered:")
    total_renders = sum(reasons_for_render.values())
    for reason, count in reasons_for_render.most_common():
        pct = count / total_renders * 100 if total_renders else 0
        print(f"  {reason:<20} {count:>6}x  ({pct:>5.1f}%)")
    
    # Detect unnecessary re-renders (parent rendered but component didn't change)
    parent_renders = reasons_for_render.get('parent_rendered', 0)
    if parent_renders > 0:
        print(f"\n⚠️  Potential Unnecessary Re-renders:")
        print(f"  {parent_renders} component renders due to parent rendering")
        print(f"  Consider: React.memo(), useMemo(), useCallback()")
    
    return {
        'commits': commits,
        'component_renders': component_renders,
        'reasons': reasons_for_render,
        'stats': {
            'total_commits': total_commits,
            'total_duration': total_duration,
            'avg_commit_duration': avg_commit_duration,
            'expensive_commits': len(expensive_commits),
            'unique_components': len(component_renders),
            'total_renders': sum(len(r) for r in component_renders.values()),
            'parent_renders': parent_renders,
        }
    }

def compare_profiler_data(prod_data: dict, fix_data: dict):
    """Compare React profiling data between prod and fix"""
    
    print("\n" + "="*80)
    print("📊 REACT RENDERING COMPARISON: PRODUCTION vs FIX")
    print("="*80)
    
    prod_stats = prod_data['stats']
    fix_stats = fix_data['stats']
    
    print(f"\n{'Metric':<40} {'Production':<20} {'Fix':<20} {'Change':<15}")
    print("─" * 80)
    
    metrics = [
        ('Total Commits', prod_stats['total_commits'], fix_stats['total_commits']),
        ('Total Render Time', f"{prod_stats['total_duration']:.2f}ms", f"{fix_stats['total_duration']:.2f}ms"),
        ('Avg Commit Duration', f"{prod_stats['avg_commit_duration']:.2f}ms", f"{fix_stats['avg_commit_duration']:.2f}ms"),
        ('Expensive Commits (>16ms)', prod_stats['expensive_commits'], fix_stats['expensive_commits']),
        ('Unique Components', prod_stats['unique_components'], fix_stats['unique_components']),
        ('Total Component Renders', prod_stats['total_renders'], fix_stats['total_renders']),
        ('Parent-Triggered Renders', prod_stats['parent_renders'], fix_stats['parent_renders']),
    ]
    
    for name, prod_val, fix_val in metrics:
        prod_str = str(prod_val)
        fix_str = str(fix_val)
        
        # Calculate change
        try:
            prod_num = float(str(prod_val).replace('ms', ''))
            fix_num = float(str(fix_val).replace('ms', ''))
            
            if prod_num > 0:
                change_pct = ((fix_num - prod_num) / prod_num) * 100
                
                # Determine if good or bad
                if 'Duration' in name or 'Time' in name or 'Renders' in name:
                    symbol = "✅" if change_pct < 0 else "⚠️" if change_pct > 0 else "➖"
                else:
                    symbol = "➖"
                
                change_str = f"{symbol} {change_pct:+.1f}%"
            else:
                change_str = "N/A"
        except:
            change_str = "N/A"
        
        print(f"{name:<40} {prod_str:<20} {fix_str:<20} {change_str:<15}")
    
    # Render reasons comparison
    print(f"\n🔍 RENDER CAUSES COMPARISON")
    print("─" * 80)
    
    all_reasons = set(prod_data['reasons'].keys()) | set(fix_data['reasons'].keys())
    
    print(f"{'Reason':<25} {'Production':<15} {'Fix':<15} {'Change':<15}")
    print("─" * 80)
    
    for reason in sorted(all_reasons):
        prod_count = prod_data['reasons'].get(reason, 0)
        fix_count = fix_data['reasons'].get(reason, 0)
        
        if prod_count > 0:
            change = ((fix_count - prod_count) / prod_count) * 100
            symbol = "⚠️" if change > 10 else "✅" if change < -10 else "➖"
            change_str = f"{symbol} {change:+.1f}%"
        else:
            change_str = "NEW" if fix_count > 0 else "N/A"
        
        print(f"{reason:<25} {prod_count:<15} {fix_count:<15} {change_str:<15}")
    
    # Performance summary
    print(f"\n" + "="*80)
    print("💡 REACT PERFORMANCE INSIGHTS")
    print("="*80)
    
    commit_change = ((fix_stats['total_commits'] - prod_stats['total_commits']) / prod_stats['total_commits'] * 100) if prod_stats['total_commits'] else 0
    duration_change = ((fix_stats['total_duration'] - prod_stats['total_duration']) / prod_stats['total_duration'] * 100) if prod_stats['total_duration'] else 0
    
    print(f"\n📈 Commits: {fix_stats['total_commits']} vs {prod_stats['total_commits']} ({commit_change:+.1f}%)")
    print(f"⏱️  Total Render Time: {fix_stats['total_duration']:.0f}ms vs {prod_stats['total_duration']:.0f}ms ({duration_change:+.1f}%)")
    
    if fix_stats['parent_renders'] > prod_stats['parent_renders']:
        increase = fix_stats['parent_renders'] - prod_stats['parent_renders']
        print(f"\n⚠️  {increase} more parent-triggered re-renders in fix")
        print(f"   Consider optimizing with React.memo() to prevent cascade re-renders")
    
    if fix_stats['expensive_commits'] > prod_stats['expensive_commits']:
        print(f"\n⚠️  {fix_stats['expensive_commits'] - prod_stats['expensive_commits']} more expensive commits (>16ms) in fix")
        print(f"   These can cause frame drops during scrolling")

def main():
    print("⚛️  React Profiler Analysis - Scrolling Performance")
    print("="*80)
    
    # Parse both profiles
    prod_data = parse_react_profiler('profiling-data.02-06-2026.13-33-49-prod-scrolling.json')
    fix_data = parse_react_profiler('profiling-data.02-06-2026.13-35-01-fix-scrolling.json')
    
    if prod_data and fix_data:
        compare_profiler_data(prod_data, fix_data)
    
    print("\n✅ React profiler analysis complete!")

if __name__ == '__main__':
    main()
