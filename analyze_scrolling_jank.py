#!/usr/bin/env python3
"""
Scrolling Performance & Jank Analysis
Analyzes CPU rendering, frame drops, and jank metrics during scroll interactions
"""

import json
from collections import defaultdict
from dataclasses import dataclass
from typing import List, Dict, Tuple
from pathlib import Path

@dataclass
class FrameMetrics:
    """Metrics for a single frame"""
    frame_id: int
    start_time: float
    duration: float
    commit_duration: float = 0
    paint_duration: float = 0
    raster_duration: float = 0
    composite_duration: float = 0
    is_dropped: bool = False
    is_janky: bool = False  # >16.67ms for 60fps

@dataclass
class ScrollMetrics:
    """Container for scroll performance metrics"""
    name: str
    total_frames: int = 0
    dropped_frames: int = 0
    janky_frames: int = 0
    avg_frame_time: float = 0
    p50_frame_time: float = 0
    p95_frame_time: float = 0
    p99_frame_time: float = 0
    max_frame_time: float = 0
    fps_avg: float = 0
    
    # CPU metrics
    main_thread_time: float = 0
    compositor_thread_time: float = 0
    raster_thread_time: float = 0
    
    # Task breakdown
    script_time: float = 0
    style_recalc_time: float = 0
    layout_time: float = 0
    paint_time: float = 0
    composite_time: float = 0
    
    # Input responsiveness
    scroll_events: int = 0
    avg_input_latency: float = 0
    max_input_latency: float = 0
    
    # Long tasks during scroll
    long_tasks_count: int = 0
    long_tasks_duration: float = 0

def parse_scrolling_trace(filepath: str) -> ScrollMetrics:
    """Parse scrolling trace and extract jank metrics"""
    print(f"\n🔍 Analyzing: {Path(filepath).name}")
    
    with open(filepath, 'r') as f:
        data = json.load(f)
    
    trace_events = data.get('traceEvents', [])
    metrics = ScrollMetrics(name=Path(filepath).stem)
    
    # Track frames and timing
    frames = defaultdict(lambda: {'start': None, 'events': [], 'duration': 0})
    frame_times = []
    
    # Track threads
    main_thread_tasks = []
    compositor_tasks = []
    raster_tasks = []
    
    # Track scroll events and latency
    scroll_events = []
    input_latencies = []
    
    # Track CPU work by category
    script_events = []
    layout_events = []
    paint_events = []
    style_events = []
    composite_events = []
    
    # Find scroll interaction period
    scroll_begin = None
    scroll_end = None
    
    for event in trace_events:
        name = event.get('name', '')
        cat = event.get('cat', '')
        ph = event.get('ph', '')
        ts = event.get('ts', 0)
        dur = event.get('dur', 0)
        pid = event.get('pid', 0)
        tid = event.get('tid', 0)
        
        # Identify scroll events
        if 'Scroll' in name or 'scroll' in name.lower():
            if name == 'ScrollBegin' or 'GestureScrollBegin' in name:
                if scroll_begin is None:
                    scroll_begin = ts
            elif name == 'ScrollEnd' or 'GestureScrollEnd' in name:
                scroll_end = ts
            
            if 'GestureScrollUpdate' in name:
                scroll_events.append({'ts': ts, 'dur': dur})
                metrics.scroll_events += 1
                
                # Track input latency
                if dur > 0:
                    input_latencies.append(dur / 1000)
        
        # Track frame lifecycle
        if name == 'FramePresented' or name == 'BeginFrame':
            frame_id = event.get('args', {}).get('frame', ts)
            if frames[frame_id]['start'] is None:
                frames[frame_id]['start'] = ts
        
        # Track rendering pipeline stages
        if dur > 0:
            # Main thread work
            if name in ['RunTask', 'ThreadControllerImpl::DoWork']:
                main_thread_tasks.append(dur / 1000)
            
            # Compositor thread
            if 'Compositor' in cat or 'cc' in cat:
                compositor_tasks.append(dur / 1000)
                composite_events.append(dur / 1000)
            
            # Rasterization
            if 'Raster' in name or 'raster' in name.lower():
                raster_tasks.append(dur / 1000)
            
            # Script execution
            if name in ['EvaluateScript', 'v8.compile', 'V8.Execute', 'FunctionCall', 'v8.run']:
                script_events.append(dur / 1000)
            
            # Layout
            if 'Layout' in name or 'UpdateLayoutTree' in name:
                layout_events.append(dur / 1000)
            
            # Paint
            if 'Paint' in name and 'blink' in cat:
                paint_events.append(dur / 1000)
            
            # Style recalculation
            if 'UpdateStyle' in name or 'RecalcStyle' in name:
                style_events.append(dur / 1000)
    
    # Analyze frame timing
    if scroll_begin and scroll_end:
        scroll_duration = (scroll_end - scroll_begin) / 1000  # ms
        
        # Find frames within scroll period
        for frame_id, frame_data in frames.items():
            if frame_data['start']:
                if scroll_begin <= frame_data['start'] <= scroll_end:
                    # Estimate frame duration (approximate)
                    # In a real scenario, we'd track DrawFrame events
                    pass
    
    # Calculate frame metrics from compositor commits
    # Look for BeginMainFrame -> Commit -> DrawFrame sequences
    commit_times = []
    for event in trace_events:
        if event.get('name') == 'Commit' and event.get('dur', 0) > 0:
            frame_time = event['dur'] / 1000  # Convert to ms
            commit_times.append(frame_time)
            
            if frame_time > 16.67:  # 60fps threshold
                metrics.janky_frames += 1
    
    # If we don't have commits, use DrawFrame or vsync events
    if not commit_times:
        for event in trace_events:
            if event.get('name') in ['DrawFrame', 'vsync', 'Display::DrawAndSwap']:
                if event.get('dur', 0) > 0:
                    frame_time = event['dur'] / 1000
                    frame_times.append(frame_time)
    else:
        frame_times = commit_times
    
    # If still no frame data, estimate from BeginFrame intervals
    if not frame_times:
        begin_frames = [e['ts'] for e in trace_events if e.get('name') == 'BeginFrame']
        begin_frames.sort()
        for i in range(1, len(begin_frames)):
            interval = (begin_frames[i] - begin_frames[i-1]) / 1000
            if interval < 100:  # Reasonable frame interval
                frame_times.append(interval)
                if interval > 16.67:
                    metrics.janky_frames += 1
    
    # Calculate statistics
    if frame_times:
        frame_times.sort()
        metrics.total_frames = len(frame_times)
        metrics.avg_frame_time = sum(frame_times) / len(frame_times)
        metrics.max_frame_time = max(frame_times)
        
        # Percentiles
        p50_idx = len(frame_times) // 2
        p95_idx = int(len(frame_times) * 0.95)
        p99_idx = int(len(frame_times) * 0.99)
        
        metrics.p50_frame_time = frame_times[p50_idx]
        metrics.p95_frame_time = frame_times[p95_idx] if p95_idx < len(frame_times) else frame_times[-1]
        metrics.p99_frame_time = frame_times[p99_idx] if p99_idx < len(frame_times) else frame_times[-1]
        
        # FPS
        if metrics.avg_frame_time > 0:
            metrics.fps_avg = 1000 / metrics.avg_frame_time
        
        # Janky frames (>16.67ms = <60fps)
        metrics.janky_frames = sum(1 for ft in frame_times if ft > 16.67)
    
    # CPU thread metrics
    metrics.main_thread_time = sum(main_thread_tasks)
    metrics.compositor_thread_time = sum(compositor_tasks)
    metrics.raster_thread_time = sum(raster_tasks)
    
    # Task breakdown
    metrics.script_time = sum(script_events)
    metrics.style_recalc_time = sum(style_events)
    metrics.layout_time = sum(layout_events)
    metrics.paint_time = sum(paint_events)
    metrics.composite_time = sum(composite_events)
    
    # Input latency
    if input_latencies:
        metrics.avg_input_latency = sum(input_latencies) / len(input_latencies)
        metrics.max_input_latency = max(input_latencies)
    
    # Long tasks during scroll
    for task_dur in main_thread_tasks:
        if task_dur > 50:  # Long task threshold
            metrics.long_tasks_count += 1
            metrics.long_tasks_duration += task_dur
    
    # Calculate dropped frames
    if metrics.total_frames > 0:
        expected_frames = metrics.total_frames
        metrics.dropped_frames = metrics.janky_frames  # Approximation
    
    return metrics

def analyze_jank(prod_metrics: ScrollMetrics, fix_metrics: ScrollMetrics):
    """Compare jank metrics between prod and fix"""
    
    print("\n" + "="*80)
    print("🎯 SCROLLING JANK ANALYSIS: PRODUCTION vs FIX")
    print("="*80)
    
    # Frame Performance
    print("\n📊 FRAME PERFORMANCE")
    print("─" * 80)
    print(f"{'Metric':<30} {'Production':<20} {'Fix':<20} {'Change':<15}")
    print("─" * 80)
    
    metrics = [
        ('Total Frames', prod_metrics.total_frames, fix_metrics.total_frames, ''),
        ('Average Frame Time (ms)', prod_metrics.avg_frame_time, fix_metrics.avg_frame_time, 'ms'),
        ('P50 Frame Time (ms)', prod_metrics.p50_frame_time, fix_metrics.p50_frame_time, 'ms'),
        ('P95 Frame Time (ms)', prod_metrics.p95_frame_time, fix_metrics.p95_frame_time, 'ms'),
        ('P99 Frame Time (ms)', prod_metrics.p99_frame_time, fix_metrics.p99_frame_time, 'ms'),
        ('Max Frame Time (ms)', prod_metrics.max_frame_time, fix_metrics.max_frame_time, 'ms'),
        ('Average FPS', prod_metrics.fps_avg, fix_metrics.fps_avg, 'fps'),
        ('Janky Frames (>16.67ms)', prod_metrics.janky_frames, fix_metrics.janky_frames, ''),
        ('Jank Rate (%)', 
         (prod_metrics.janky_frames / prod_metrics.total_frames * 100 if prod_metrics.total_frames else 0),
         (fix_metrics.janky_frames / fix_metrics.total_frames * 100 if fix_metrics.total_frames else 0),
         '%'),
    ]
    
    for name, prod_val, fix_val, unit in metrics:
        if isinstance(prod_val, float):
            prod_str = f"{prod_val:.2f} {unit}".strip()
            fix_str = f"{fix_val:.2f} {unit}".strip()
            
            if prod_val > 0:
                change = ((fix_val - prod_val) / prod_val) * 100
                symbol = "✅" if (change < 0 and 'Time' in name) or (change > 0 and 'FPS' in name) else "⚠️" if change != 0 else "➖"
                change_str = f"{symbol} {change:+.1f}%"
            else:
                change_str = "N/A"
        else:
            prod_str = f"{prod_val} {unit}".strip()
            fix_str = f"{fix_val} {unit}".strip()
            
            if prod_val > 0:
                change = ((fix_val - prod_val) / prod_val) * 100
                symbol = "✅" if change < 0 else "⚠️" if change > 0 else "➖"
                change_str = f"{symbol} {change:+.1f}%"
            else:
                change_str = "N/A"
        
        print(f"{name:<30} {prod_str:<20} {fix_str:<20} {change_str:<15}")
    
    # CPU Rendering Work
    print("\n💻 CPU RENDERING BREAKDOWN")
    print("─" * 80)
    print(f"{'Thread/Task':<30} {'Production (ms)':<20} {'Fix (ms)':<20} {'Change':<15}")
    print("─" * 80)
    
    cpu_metrics = [
        ('Main Thread Time', prod_metrics.main_thread_time, fix_metrics.main_thread_time),
        ('Compositor Thread Time', prod_metrics.compositor_thread_time, fix_metrics.compositor_thread_time),
        ('Raster Thread Time', prod_metrics.raster_thread_time, fix_metrics.raster_thread_time),
        ('─── Task Breakdown ───', 0, 0),
        ('Script Execution', prod_metrics.script_time, fix_metrics.script_time),
        ('Style Recalculation', prod_metrics.style_recalc_time, fix_metrics.style_recalc_time),
        ('Layout', prod_metrics.layout_time, fix_metrics.layout_time),
        ('Paint', prod_metrics.paint_time, fix_metrics.paint_time),
        ('Composite', prod_metrics.composite_time, fix_metrics.composite_time),
    ]
    
    for name, prod_val, fix_val in cpu_metrics:
        if '───' in name:
            print(f"{name:<30}")
            continue
            
        prod_str = f"{prod_val:.2f}"
        fix_str = f"{fix_val:.2f}"
        
        if prod_val > 0:
            change = ((fix_val - prod_val) / prod_val) * 100
            symbol = "✅" if change < 0 else "⚠️" if change > 0 else "➖"
            change_str = f"{symbol} {change:+.1f}%"
        else:
            change_str = "N/A" if fix_val == 0 else f"⚠️ +new"
        
        print(f"{name:<30} {prod_str:<20} {fix_str:<20} {change_str:<15}")
    
    # Input Responsiveness
    print("\n⚡ INPUT RESPONSIVENESS")
    print("─" * 80)
    
    input_metrics = [
        ('Scroll Events', prod_metrics.scroll_events, fix_metrics.scroll_events, ''),
        ('Avg Input Latency', prod_metrics.avg_input_latency, fix_metrics.avg_input_latency, 'ms'),
        ('Max Input Latency', prod_metrics.max_input_latency, fix_metrics.max_input_latency, 'ms'),
        ('Long Tasks (>50ms)', prod_metrics.long_tasks_count, fix_metrics.long_tasks_count, ''),
        ('Long Tasks Duration', prod_metrics.long_tasks_duration, fix_metrics.long_tasks_duration, 'ms'),
    ]
    
    print(f"{'Metric':<30} {'Production':<20} {'Fix':<20} {'Change':<15}")
    print("─" * 80)
    
    for name, prod_val, fix_val, unit in input_metrics:
        if isinstance(prod_val, float):
            prod_str = f"{prod_val:.2f} {unit}".strip()
            fix_str = f"{fix_val:.2f} {unit}".strip()
        else:
            prod_str = f"{prod_val} {unit}".strip()
            fix_str = f"{fix_val} {unit}".strip()
        
        if prod_val > 0:
            change = ((fix_val - prod_val) / prod_val) * 100
            symbol = "✅" if change < 0 else "⚠️" if change > 0 else "➖"
            change_str = f"{symbol} {change:+.1f}%"
        else:
            change_str = "N/A" if fix_val == 0 else f"⚠️ +new"
        
        print(f"{name:<30} {prod_str:<20} {fix_str:<20} {change_str:<15}")

def generate_jank_summary(prod_metrics: ScrollMetrics, fix_metrics: ScrollMetrics):
    """Generate jank summary report"""
    
    print("\n" + "="*80)
    print("📋 JANK SUMMARY & RECOMMENDATIONS")
    print("="*80)
    
    # Calculate jank improvements
    jank_rate_prod = (prod_metrics.janky_frames / prod_metrics.total_frames * 100) if prod_metrics.total_frames else 0
    jank_rate_fix = (fix_metrics.janky_frames / fix_metrics.total_frames * 100) if fix_metrics.total_frames else 0
    
    print(f"\n🎯 JANK RATE")
    print(f"  Production: {jank_rate_prod:.1f}% ({prod_metrics.janky_frames}/{prod_metrics.total_frames} frames)")
    print(f"  Fix:        {jank_rate_fix:.1f}% ({fix_metrics.janky_frames}/{fix_metrics.total_frames} frames)")
    
    if jank_rate_prod > 0:
        jank_improvement = ((jank_rate_prod - jank_rate_fix) / jank_rate_prod) * 100
        if jank_improvement > 0:
            print(f"  ✅ Jank reduced by {jank_improvement:.1f}%")
        elif jank_improvement < 0:
            print(f"  ⚠️  Jank increased by {abs(jank_improvement):.1f}%")
        else:
            print(f"  ➖ No change in jank rate")
    
    # FPS comparison
    print(f"\n📈 FRAME RATE")
    print(f"  Production: {prod_metrics.fps_avg:.1f} fps avg")
    print(f"  Fix:        {fix_metrics.fps_avg:.1f} fps avg")
    
    # 60fps target assessment
    print(f"\n🎯 60 FPS TARGET")
    prod_meets = "✅ MEETS" if prod_metrics.p95_frame_time <= 16.67 else "❌ FAILS"
    fix_meets = "✅ MEETS" if fix_metrics.p95_frame_time <= 16.67 else "❌ FAILS"
    print(f"  Production P95: {prod_metrics.p95_frame_time:.2f}ms {prod_meets}")
    print(f"  Fix P95:        {fix_metrics.p95_frame_time:.2f}ms {fix_meets}")
    
    # Identify jank causes
    print(f"\n🔍 JANK CAUSES")
    
    print(f"\n  Production:")
    identify_jank_causes(prod_metrics)
    
    print(f"\n  Fix:")
    identify_jank_causes(fix_metrics)

def identify_jank_causes(metrics: ScrollMetrics):
    """Identify likely causes of jank"""
    causes = []
    
    if metrics.script_time > 500:
        causes.append(f"⚠️  Heavy script execution ({metrics.script_time:.0f}ms)")
    
    if metrics.layout_time > 200:
        causes.append(f"⚠️  Expensive layout ({metrics.layout_time:.0f}ms)")
    
    if metrics.paint_time > 200:
        causes.append(f"⚠️  Expensive paint ({metrics.paint_time:.0f}ms)")
    
    if metrics.style_recalc_time > 100:
        causes.append(f"⚠️  Heavy style recalculation ({metrics.style_recalc_time:.0f}ms)")
    
    if metrics.long_tasks_count > 0:
        avg_long_task = metrics.long_tasks_duration / metrics.long_tasks_count
        causes.append(f"⚠️  {metrics.long_tasks_count} long tasks (avg {avg_long_task:.0f}ms)")
    
    if metrics.max_input_latency > 100:
        causes.append(f"⚠️  High input latency (max {metrics.max_input_latency:.0f}ms)")
    
    if not causes:
        print("    ✅ No major jank causes identified")
    else:
        for cause in causes:
            print(f"    {cause}")

def main():
    print("🎢 Scrolling Performance & Jank Analysis")
    print("="*80)
    
    # Parse traces
    prod_metrics = parse_scrolling_trace('Trace-20260206T131156-prod-scrolling.json')
    fix_metrics = parse_scrolling_trace('Trace-20260206T131222-fix-scrolling.json')
    
    # Compare
    analyze_jank(prod_metrics, fix_metrics)
    
    # Summary
    generate_jank_summary(prod_metrics, fix_metrics)
    
    print("\n✅ Analysis complete!")

if __name__ == '__main__':
    main()
