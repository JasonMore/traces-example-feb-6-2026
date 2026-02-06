#!/usr/bin/env python3
"""
Deep Dive React Profiler Analysis for Fix Version
Focus on identifying expensive re-renders and optimization opportunities
"""

import json
from collections import defaultdict, Counter
from pathlib import Path

def analyze_fix_profiler_detailed():
    """Detailed analysis of fix version React profiling"""
    
    print("⚛️  DEEP DIVE: React Rendering in Fix Version During Scrolling")
    print("="*80)
    
    with open('profiling-data.02-06-2026.13-35-01-fix-scrolling.json', 'r') as f:
        data = json.load(f)
    
    root_data = data['dataForRoots'][0]
    commit_data = root_data.get('commitData', [])
    fiber_data = root_data.get('fiberLocations', {})
    
    print(f"\n📊 Overview:")
    print(f"  Total commits during scroll: {len(commit_data)}")
    
    # Analyze commit distribution over time
    if commit_data:
        first_ts = commit_data[0].get('timestamp', 0)
        last_ts = commit_data[-1].get('timestamp', 0)
        duration_ms = last_ts - first_ts
        duration_s = duration_ms / 1000
        
        print(f"  Scroll duration: {duration_ms:.0f}ms ({duration_s:.2f}s)")
        print(f"  Commits per second: {len(commit_data) / duration_s:.1f}")
        print(f"  Time between commits: {duration_ms / len(commit_data):.1f}ms avg")
    
    # Analyze commit sizes and timings
    commit_durations = []
    commit_component_counts = []
    commits_by_priority = Counter()
    
    expensive_commits = []  # >5ms
    very_expensive_commits = []  # >10ms
    
    component_render_tracker = defaultdict(lambda: {
        'count': 0,
        'total_time': 0,
        'max_time': 0,
        'commits': []
    })
    
    # Track reasons per component
    component_reasons = defaultdict(Counter)
    
    for commit_idx, commit in enumerate(commit_data):
        duration = commit.get('duration', 0)
        timestamp = commit.get('timestamp', 0)
        priority = commit.get('priorityLevel', 'unknown')
        
        commit_durations.append(duration)
        commits_by_priority[priority] += 1
        
        fiber_actual_durations = commit.get('fiberActualDurations', [])
        change_descriptions = commit.get('changeDescriptions', [])
        
        commit_component_counts.append(len(fiber_actual_durations))
        
        if duration > 5:
            expensive_commits.append({
                'idx': commit_idx,
                'duration': duration,
                'timestamp': timestamp,
                'components': len(fiber_actual_durations)
            })
        
        if duration > 10:
            very_expensive_commits.append({
                'idx': commit_idx,
                'duration': duration,
                'components': len(fiber_actual_durations)
            })
        
        # Track each component render
        for fiber_id, actual_duration in fiber_actual_durations:
            fiber_info = fiber_data.get(str(fiber_id), {})
            display_name = fiber_info.get('displayName', f'Component_{fiber_id}')
            
            component_render_tracker[display_name]['count'] += 1
            component_render_tracker[display_name]['total_time'] += actual_duration
            component_render_tracker[display_name]['max_time'] = max(
                component_render_tracker[display_name]['max_time'],
                actual_duration
            )
            component_render_tracker[display_name]['commits'].append(commit_idx)
            
            # Find render reason
            reason = 'unknown'
            for change_fiber_id, change_info in change_descriptions or []:
                if change_fiber_id == fiber_id:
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
            
            component_reasons[display_name][reason] += 1
    
    # Statistics
    print(f"\n⏱️  Commit Performance:")
    commit_durations.sort()
    avg_duration = sum(commit_durations) / len(commit_durations)
    p50 = commit_durations[len(commit_durations)//2]
    p95 = commit_durations[int(len(commit_durations)*0.95)]
    p99 = commit_durations[int(len(commit_durations)*0.99)]
    max_duration = max(commit_durations)
    
    print(f"  Average: {avg_duration:.2f}ms")
    print(f"  P50: {p50:.2f}ms")
    print(f"  P95: {p95:.2f}ms")
    print(f"  P99: {p99:.2f}ms")
    print(f"  Max: {max_duration:.2f}ms")
    
    print(f"\n📦 Component Count per Commit:")
    avg_components = sum(commit_component_counts) / len(commit_component_counts)
    max_components = max(commit_component_counts)
    print(f"  Average: {avg_components:.1f} components")
    print(f"  Max: {max_components} components")
    
    print(f"\n🎯 Commit Priority Distribution:")
    for priority, count in commits_by_priority.most_common():
        pct = count / len(commit_data) * 100
        print(f"  {priority:<20} {count:>5} ({pct:>5.1f}%)")
    
    # Expensive commits
    print(f"\n⚠️  Expensive Commits:")
    print(f"  >5ms:  {len(expensive_commits)} commits ({len(expensive_commits)/len(commit_data)*100:.1f}%)")
    print(f"  >10ms: {len(very_expensive_commits)} commits ({len(very_expensive_commits)/len(commit_data)*100:.1f}%)")
    
    if expensive_commits:
        print(f"\n  Top 5 most expensive commits:")
        for commit in sorted(expensive_commits, key=lambda x: x['duration'], reverse=True)[:5]:
            print(f"    Commit #{commit['idx']}: {commit['duration']:.2f}ms ({commit['components']} components)")
    
    # Component analysis
    print(f"\n🧩 Component Rendering Analysis:")
    print(f"  Unique components: {len(component_render_tracker)}")
    total_renders = sum(info['count'] for info in component_render_tracker.values())
    print(f"  Total renders: {total_renders}")
    
    # Find components rendering on every commit
    frequent_renderers = {
        name: info for name, info in component_render_tracker.items()
        if info['count'] > len(commit_data) * 0.5  # Rendered in >50% of commits
    }
    
    if frequent_renderers:
        print(f"\n🔄 Components Rendering Frequently (>50% of commits):")
        for name, info in sorted(frequent_renderers.items(), key=lambda x: x[1]['count'], reverse=True)[:10]:
            pct = info['count'] / len(commit_data) * 100
            avg_time = info['total_time'] / info['count']
            print(f"  {name[:45]:<45} {info['count']:>4}x ({pct:>5.1f}%) avg:{avg_time:>6.2f}ms total:{info['total_time']:>8.2f}ms")
    
    # Find the most expensive components
    print(f"\n💰 Most Expensive Components (by total render time):")
    by_total_time = sorted(component_render_tracker.items(), key=lambda x: x[1]['total_time'], reverse=True)
    
    for name, info in by_total_time[:15]:
        avg_time = info['total_time'] / info['count']
        print(f"  {name[:45]:<45} total:{info['total_time']:>8.2f}ms ({info['count']:>4}x @ {avg_time:>5.2f}ms)")
    
    # Find components with slowest individual renders
    print(f"\n🐌 Components with Slowest Individual Renders:")
    by_max_time = sorted(component_render_tracker.items(), key=lambda x: x[1]['max_time'], reverse=True)
    
    for name, info in by_max_time[:15]:
        avg_time = info['total_time'] / info['count']
        print(f"  {name[:45]:<45} max:{info['max_time']:>6.2f}ms avg:{avg_time:>5.2f}ms ({info['count']:>4}x)")
    
    # Analyze render reasons for top components
    print(f"\n🔍 Why Top Components Are Re-rendering:")
    top_by_count = sorted(component_render_tracker.items(), key=lambda x: x[1]['count'], reverse=True)[:5]
    
    for name, info in top_by_count:
        reasons = component_reasons[name]
        print(f"\n  {name}:")
        print(f"    Rendered {info['count']}x, total time: {info['total_time']:.2f}ms")
        total_reason_count = sum(reasons.values())
        for reason, count in reasons.most_common():
            pct = count / total_reason_count * 100 if total_reason_count else 0
            print(f"      {reason:<20} {count:>4}x ({pct:>5.1f}%)")
    
    # Find potential optimization opportunities
    print(f"\n" + "="*80)
    print("🎯 OPTIMIZATION OPPORTUNITIES")
    print("="*80)
    
    # 1. Components re-rendering due to parent
    parent_triggered = {
        name: info for name, info in component_render_tracker.items()
        if component_reasons[name].get('parent_rendered', 0) > 5
    }
    
    if parent_triggered:
        print(f"\n1️⃣  Components frequently re-rendering due to parent:")
        print(f"   Consider wrapping with React.memo()\n")
        for name, info in sorted(parent_triggered.items(), 
                                key=lambda x: component_reasons[x[0]].get('parent_rendered', 0), 
                                reverse=True)[:10]:
            parent_count = component_reasons[name].get('parent_rendered', 0)
            print(f"   {name[:50]:<50} {parent_count:>4}x parent renders")
    
    # 2. Components with many prop changes
    prop_triggered = {
        name: info for name, info in component_render_tracker.items()
        if component_reasons[name].get('props_changed', 0) > 10
    }
    
    if prop_triggered:
        print(f"\n2️⃣  Components with frequent prop changes:")
        print(f"   Check if props are being recreated unnecessarily")
        print(f"   Consider useMemo() for complex prop values\n")
        for name, info in sorted(prop_triggered.items(),
                                key=lambda x: component_reasons[x[0]].get('props_changed', 0),
                                reverse=True)[:10]:
            prop_count = component_reasons[name].get('props_changed', 0)
            print(f"   {name[:50]:<50} {prop_count:>4}x prop changes")
    
    # 3. Expensive individual renders
    slow_renders = {name: info for name, info in component_render_tracker.items() if info['max_time'] > 3}
    
    if slow_renders:
        print(f"\n3️⃣  Components with slow individual renders (>3ms):")
        print(f"   Profile these components for optimization\n")
        for name, info in sorted(slow_renders.items(), key=lambda x: x[1]['max_time'], reverse=True)[:10]:
            print(f"   {name[:50]:<50} max:{info['max_time']:>6.2f}ms")
    
    # 4. Components rendering on every commit
    always_rendering = {
        name: info for name, info in component_render_tracker.items()
        if info['count'] == len(commit_data)
    }
    
    if always_rendering:
        print(f"\n4️⃣  Components rendering on EVERY commit ({len(always_rendering)} found):")
        print(f"   These drive all downstream re-renders - optimize first!\n")
        for name, info in sorted(always_rendering.items(), key=lambda x: x[1]['total_time'], reverse=True)[:10]:
            avg_time = info['total_time'] / info['count']
            print(f"   {name[:50]:<50} {info['count']:>4}x @ {avg_time:>5.2f}ms avg")

def main():
    analyze_fix_profiler_detailed()
    print("\n✅ Detailed React profiler analysis complete!")

if __name__ == '__main__':
    main()
