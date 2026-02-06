#!/usr/bin/env python3
"""
Normalized Scrolling Analysis - Apples to Apples Comparison
Segments scroll sessions and normalizes metrics by time/distance/events
"""

import json
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple
from collections import defaultdict

@dataclass
class ScrollSession:
    """A discrete scrolling interaction session"""
    start_time: float
    end_time: float
    duration: float
    scroll_distance: float = 0
    scroll_events: int = 0
    frames: int = 0
    janky_frames: int = 0
    main_thread_time: float = 0
    layout_time: float = 0
    script_time: float = 0
    long_tasks: int = 0
    dom_nodes_start: int = 0
    dom_nodes_end: int = 0

def extract_scroll_sessions(filepath: str) -> Tuple[List[ScrollSession], dict]:
    """Extract discrete scroll sessions from trace"""
    print(f"\n{'='*80}")
    print(f"📊 Analyzing: {Path(filepath).name}")
    print(f"{'='*80}")
    
    with open(filepath, 'r') as f:
        data = json.load(f)
    
    trace_events = data.get('traceEvents', [])
    
    # Find all scroll-related events
    scroll_begin_events = []
    scroll_update_events = []
    scroll_end_events = []
    
    # Track DOM size
    dom_node_counts = []
    
    # Find trace time boundaries
    min_ts = float('inf')
    max_ts = 0
    
    for event in trace_events:
        ts = event.get('ts', 0)
        name = event.get('name', '')
        
        if ts > 0:
            min_ts = min(min_ts, ts)
            max_ts = max(max_ts, ts)
        
        # Scroll events
        if 'GestureScrollBegin' in name or name == 'ScrollBegin':
            scroll_begin_events.append(event)
        elif 'GestureScrollUpdate' in name or name == 'ScrollUpdate':
            scroll_update_events.append(event)
        elif 'GestureScrollEnd' in name or name == 'ScrollEnd':
            scroll_end_events.append(event)
        
        # DOM node count
        if name == 'UpdateLayoutTree' and 'elementCount' in event.get('args', {}):
            dom_node_counts.append({
                'ts': ts,
                'count': event['args']['elementCount']
            })
    
    print(f"\n📍 Scroll Event Discovery:")
    print(f"  Begin events: {len(scroll_begin_events)}")
    print(f"  Update events: {len(scroll_update_events)}")
    print(f"  End events: {len(scroll_end_events)}")
    
    # If no explicit begin/end, use scroll updates to define sessions
    sessions = []
    
    if scroll_begin_events and scroll_end_events:
        # Use explicit begin/end markers
        for begin_event in scroll_begin_events:
            begin_ts = begin_event['ts']
            # Find corresponding end
            end_ts = None
            for end_event in scroll_end_events:
                if end_event['ts'] > begin_ts:
                    end_ts = end_event['ts']
                    break
            
            if end_ts is None:
                end_ts = max_ts
            
            session = ScrollSession(
                start_time=begin_ts,
                end_time=end_ts,
                duration=(end_ts - begin_ts) / 1000  # ms
            )
            sessions.append(session)
    else:
        # Group scroll updates into sessions (gap >100ms = new session)
        if scroll_update_events:
            scroll_update_events.sort(key=lambda x: x['ts'])
            
            current_session_start = scroll_update_events[0]['ts']
            last_update_ts = current_session_start
            
            for i, event in enumerate(scroll_update_events):
                ts = event['ts']
                gap = (ts - last_update_ts) / 1000  # ms
                
                # If gap >100ms, start new session
                if gap > 100:
                    session = ScrollSession(
                        start_time=current_session_start,
                        end_time=last_update_ts,
                        duration=(last_update_ts - current_session_start) / 1000
                    )
                    sessions.append(session)
                    current_session_start = ts
                
                last_update_ts = ts
            
            # Add final session
            session = ScrollSession(
                start_time=current_session_start,
                end_time=last_update_ts,
                duration=(last_update_ts - current_session_start) / 1000
            )
            sessions.append(session)
    
    # If still no sessions, treat entire trace as one session
    if not sessions:
        print("  ⚠️  No discrete sessions found, using entire trace duration")
        sessions = [ScrollSession(
            start_time=min_ts,
            end_time=max_ts,
            duration=(max_ts - min_ts) / 1000
        )]
    
    print(f"\n📦 Identified {len(sessions)} scroll session(s)")
    
    # Calculate metrics for each session
    for session_idx, session in enumerate(sessions):
        print(f"\n  Session {session_idx + 1}: {session.duration:.0f}ms duration")
        
        # Count scroll events in session
        session.scroll_events = sum(1 for e in scroll_update_events 
                                   if session.start_time <= e['ts'] <= session.end_time)
        
        # Calculate scroll distance (from scroll updates)
        scroll_deltas = []
        for event in scroll_update_events:
            if session.start_time <= event['ts'] <= session.end_time:
                args = event.get('args', {})
                delta_y = args.get('deltaY', 0) or args.get('delta_y', 0)
                if delta_y:
                    scroll_deltas.append(abs(delta_y))
        
        session.scroll_distance = sum(scroll_deltas)
        
        # DOM nodes during session
        session_dom_counts = [d['count'] for d in dom_node_counts 
                             if session.start_time <= d['ts'] <= session.end_time]
        if session_dom_counts:
            session.dom_nodes_start = session_dom_counts[0]
            session.dom_nodes_end = session_dom_counts[-1]
        
        # Analyze all events within session timeframe
        frames_in_session = set()
        
        for event in trace_events:
            ts = event.get('ts', 0)
            dur = event.get('dur', 0)
            name = event.get('name', '')
            
            if not (session.start_time <= ts <= session.end_time):
                continue
            
            # Frame tracking
            if name in ['Commit', 'DrawFrame', 'BeginFrame']:
                frames_in_session.add(ts)
                if dur > 16670:  # >16.67ms = janky
                    session.janky_frames += 1
            
            # Task timing
            if dur > 0:
                if name in ['RunTask', 'ThreadControllerImpl::DoWork']:
                    session.main_thread_time += dur / 1000
                    if dur > 50000:
                        session.long_tasks += 1
                
                if 'Layout' in name or 'UpdateLayoutTree' in name:
                    session.layout_time += dur / 1000
                
                if name in ['EvaluateScript', 'V8.Execute', 'FunctionCall']:
                    session.script_time += dur / 1000
        
        session.frames = len(frames_in_session)
        
        print(f"    Scroll events: {session.scroll_events}")
        print(f"    Scroll distance: {session.scroll_distance:.0f}px")
        print(f"    Frames: {session.frames} ({session.janky_frames} janky)")
        print(f"    DOM nodes: {session.dom_nodes_start} → {session.dom_nodes_end}")
    
    # Overall stats
    overall_stats = {
        'total_duration': sum(s.duration for s in sessions),
        'total_scroll_events': sum(s.scroll_events for s in sessions),
        'total_scroll_distance': sum(s.scroll_distance for s in sessions),
        'total_frames': sum(s.frames for s in sessions),
        'total_janky_frames': sum(s.janky_frames for s in sessions),
        'total_long_tasks': sum(s.long_tasks for s in sessions),
        'avg_dom_nodes': sum(s.dom_nodes_end for s in sessions if s.dom_nodes_end > 0) / max(1, len([s for s in sessions if s.dom_nodes_end > 0])),
    }
    
    return sessions, overall_stats

def normalize_and_compare(prod_sessions: List[ScrollSession], prod_stats: dict,
                          fix_sessions: List[ScrollSession], fix_stats: dict):
    """Create normalized comparison"""
    
    print("\n" + "="*80)
    print("📊 NORMALIZED COMPARISON (Apples-to-Apples)")
    print("="*80)
    
    # Calculate normalized metrics (per second, per event, per pixel)
    
    def calc_normalized(sessions, stats):
        total_duration_s = stats['total_duration'] / 1000  # Convert to seconds
        
        return {
            # Per second metrics
            'events_per_sec': stats['total_scroll_events'] / total_duration_s if total_duration_s else 0,
            'frames_per_sec': stats['total_frames'] / total_duration_s if total_duration_s else 0,
            'janky_frames_per_sec': stats['total_janky_frames'] / total_duration_s if total_duration_s else 0,
            'long_tasks_per_sec': stats['total_long_tasks'] / total_duration_s if total_duration_s else 0,
            
            # Per scroll event metrics
            'ms_per_event': stats['total_duration'] / stats['total_scroll_events'] if stats['total_scroll_events'] else 0,
            'jank_rate': (stats['total_janky_frames'] / stats['total_frames'] * 100) if stats['total_frames'] else 0,
            
            # Overall efficiency
            'avg_session_duration': stats['total_duration'] / len(sessions),
            'avg_events_per_session': stats['total_scroll_events'] / len(sessions),
            'avg_dom_nodes': stats['avg_dom_nodes'],
        }
    
    prod_norm = calc_normalized(prod_sessions, prod_stats)
    fix_norm = calc_normalized(fix_sessions, fix_stats)
    
    # Display raw stats first
    print("\n📏 RAW MEASUREMENTS")
    print("─" * 80)
    print(f"{'Metric':<35} {'Production':<20} {'Fix':<20}")
    print("─" * 80)
    
    raw_metrics = [
        ('Number of Sessions', len(prod_sessions), len(fix_sessions)),
        ('Total Duration', f"{prod_stats['total_duration']:.0f} ms", f"{fix_stats['total_duration']:.0f} ms"),
        ('Total Scroll Events', prod_stats['total_scroll_events'], fix_stats['total_scroll_events']),
        ('Total Scroll Distance', f"{prod_stats['total_scroll_distance']:.0f} px", f"{fix_stats['total_scroll_distance']:.0f} px"),
        ('Total Frames', prod_stats['total_frames'], prod_stats['total_frames']),
        ('Total Janky Frames', prod_stats['total_janky_frames'], fix_stats['total_janky_frames']),
        ('Total Long Tasks', prod_stats['total_long_tasks'], fix_stats['total_long_tasks']),
        ('Average DOM Nodes', f"{prod_stats['avg_dom_nodes']:.0f}", f"{fix_stats['avg_dom_nodes']:.0f}"),
    ]
    
    for name, prod, fix in raw_metrics:
        print(f"{name:<35} {str(prod):<20} {str(fix):<20}")
    
    # Display normalized comparison
    print("\n📊 NORMALIZED METRICS (Per Second)")
    print("─" * 80)
    print(f"{'Metric':<35} {'Production':<20} {'Fix':<20} {'Change':<15}")
    print("─" * 80)
    
    norm_metrics = [
        ('Scroll Events/sec', prod_norm['events_per_sec'], fix_norm['events_per_sec'], 'neutral'),
        ('Frames Rendered/sec', prod_norm['frames_per_sec'], fix_norm['frames_per_sec'], 'higher_better'),
        ('Janky Frames/sec', prod_norm['janky_frames_per_sec'], fix_norm['janky_frames_per_sec'], 'lower_better'),
        ('Long Tasks/sec', prod_norm['long_tasks_per_sec'], fix_norm['long_tasks_per_sec'], 'lower_better'),
    ]
    
    for name, prod_val, fix_val, preference in norm_metrics:
        prod_str = f"{prod_val:.2f}"
        fix_str = f"{fix_val:.2f}"
        
        if prod_val > 0:
            change_pct = ((fix_val - prod_val) / prod_val) * 100
            
            if preference == 'lower_better':
                symbol = "✅" if change_pct < 0 else "⚠️" if change_pct > 0 else "➖"
            elif preference == 'higher_better':
                symbol = "✅" if change_pct > 0 else "⚠️" if change_pct < 0 else "➖"
            else:
                symbol = "➖"
            
            change_str = f"{symbol} {change_pct:+.1f}%"
        else:
            change_str = "N/A"
        
        print(f"{name:<35} {prod_str:<20} {fix_str:<20} {change_str:<15}")
    
    # Per event metrics
    print("\n📊 EFFICIENCY METRICS")
    print("─" * 80)
    print(f"{'Metric':<35} {'Production':<20} {'Fix':<20} {'Change':<15}")
    print("─" * 80)
    
    efficiency_metrics = [
        ('Jank Rate', f"{prod_norm['jank_rate']:.1f}%", f"{fix_norm['jank_rate']:.1f}%", 'lower_better'),
        ('Avg Session Duration', f"{prod_norm['avg_session_duration']:.0f} ms", f"{fix_norm['avg_session_duration']:.0f} ms", 'neutral'),
        ('Avg Events per Session', f"{prod_norm['avg_events_per_session']:.1f}", f"{fix_norm['avg_events_per_session']:.1f}", 'neutral'),
        ('Time per Scroll Event', f"{prod_norm['ms_per_event']:.2f} ms", f"{fix_norm['ms_per_event']:.2f} ms", 'neutral'),
        ('Avg DOM Complexity', f"{prod_norm['avg_dom_nodes']:.0f} nodes", f"{fix_norm['avg_dom_nodes']:.0f} nodes", 'neutral'),
    ]
    
    for name, prod_str, fix_str, preference in efficiency_metrics:
        # Extract numeric value for comparison
        prod_val = float(prod_str.split()[0].rstrip('%'))
        fix_val = float(fix_str.split()[0].rstrip('%'))
        
        if prod_val > 0:
            change_pct = ((fix_val - prod_val) / prod_val) * 100
            
            if preference == 'lower_better':
                symbol = "✅" if change_pct < 0 else "⚠️" if change_pct > 0 else "➖"
            elif preference == 'higher_better':
                symbol = "✅" if change_pct > 0 else "⚠️" if change_pct < 0 else "➖"
            else:
                symbol = "➖"
            
            change_str = f"{symbol} {change_pct:+.1f}%"
        else:
            change_str = "N/A"
        
        print(f"{name:<35} {prod_str:<20} {fix_str:<20} {change_str:<15}")
    
    # Summary
    print("\n" + "="*80)
    print("💡 NORMALIZED ANALYSIS SUMMARY")
    print("="*80)
    
    print(f"\n📌 Context Adjustment:")
    duration_ratio = fix_stats['total_duration'] / prod_stats['total_duration']
    event_ratio = fix_stats['total_scroll_events'] / prod_stats['total_scroll_events'] if prod_stats['total_scroll_events'] else 0
    
    print(f"  • Fix trace was {duration_ratio:.1f}x the duration of prod")
    print(f"  • Fix had {event_ratio:.1f}x the scroll events of prod")
    print(f"  • After normalization, metrics are comparable")
    
    print(f"\n🎯 Key Findings (Normalized):")
    
    # Determine wins/losses
    findings = []
    
    jank_rate_change = ((fix_norm['jank_rate'] - prod_norm['jank_rate']) / prod_norm['jank_rate'] * 100) if prod_norm['jank_rate'] else 0
    if abs(jank_rate_change) > 10:
        if jank_rate_change < 0:
            findings.append(f"  ✅ Jank rate improved by {abs(jank_rate_change):.1f}%")
        else:
            findings.append(f"  ⚠️  Jank rate worsened by {jank_rate_change:.1f}%")
    
    long_tasks_change = ((fix_norm['long_tasks_per_sec'] - prod_norm['long_tasks_per_sec']) / prod_norm['long_tasks_per_sec'] * 100) if prod_norm['long_tasks_per_sec'] else 0
    if abs(long_tasks_change) > 10:
        if long_tasks_change < 0:
            findings.append(f"  ✅ Long tasks/sec reduced by {abs(long_tasks_change):.1f}%")
        else:
            findings.append(f"  ⚠️  Long tasks/sec increased by {long_tasks_change:.1f}%")
    
    if not findings:
        findings.append("  ➖ Performance is roughly equivalent after normalization")
    
    for finding in findings:
        print(finding)

def main():
    print("🔄 Normalized Scrolling Analysis")
    print("Creating apples-to-apples comparison by normalizing for scroll amount\n")
    
    # Analyze both traces
    prod_sessions, prod_stats = extract_scroll_sessions('Trace-20260206T131156-prod-scrolling.json')
    fix_sessions, fix_stats = extract_scroll_sessions('Trace-20260206T131222-fix-scrolling.json')
    
    # Compare normalized
    normalize_and_compare(prod_sessions, prod_stats, fix_sessions, fix_stats)
    
    print("\n✅ Normalized analysis complete!")

if __name__ == '__main__':
    main()
