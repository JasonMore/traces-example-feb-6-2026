#!/usr/bin/env python3
"""
Chrome Profile Trace Analysis
Compares loading states between production and fix versions
"""

import json
import glob
from pathlib import Path
from collections import defaultdict
import statistics
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class LoadingMetrics:
    """Container for loading performance metrics"""
    name: str
    first_paint: float = 0
    first_contentful_paint: float = 0
    dom_content_loaded: float = 0
    load_event: float = 0
    largest_contentful_paint: float = 0
    cumulative_layout_shift: float = 0
    total_blocking_time: float = 0
    script_duration: float = 0
    layout_duration: float = 0
    paint_duration: float = 0
    total_duration: float = 0
    long_tasks_count: int = 0
    long_tasks_duration: float = 0

def parse_trace_file(filepath: str) -> LoadingMetrics:
    """Parse a Chrome trace JSON file and extract loading metrics"""
    print(f"\n📊 Parsing: {Path(filepath).name}")
    
    with open(filepath, 'r') as f:
        data = json.load(f)
    
    trace_events = data.get('traceEvents', [])
    metrics = LoadingMetrics(name=Path(filepath).stem)
    
    # Track timestamps
    start_time = None
    end_time = None
    
    # Event tracking
    paint_events = []
    layout_events = []
    script_events = []
    long_tasks = []
    
    for event in trace_events:
        name = event.get('name', '')
        cat = event.get('cat', '')
        ph = event.get('ph', '')
        ts = event.get('ts', 0)
        dur = event.get('dur', 0)
        
        # Track overall timeline
        if ts > 0:
            if start_time is None or ts < start_time:
                start_time = ts
            event_end = ts + dur
            if end_time is None or event_end > end_time:
                end_time = event_end
        
        # First Paint
        if name == 'firstPaint':
            metrics.first_paint = ts / 1000  # Convert to ms
        
        # First Contentful Paint
        if name == 'firstContentfulPaint':
            metrics.first_contentful_paint = ts / 1000
        
        # Largest Contentful Paint
        if name == 'largestContentfulPaint::Candidate':
            metrics.largest_contentful_paint = ts / 1000
        
        # DOM Content Loaded
        if name == 'domContentLoadedEventEnd':
            metrics.dom_content_loaded = ts / 1000
        
        # Load Event
        if name == 'loadEventEnd':
            metrics.load_event = ts / 1000
        
        # Layout Shift
        if name == 'LayoutShift' and 'score' in event.get('args', {}):
            metrics.cumulative_layout_shift += event['args'].get('score', 0)
        
        # Paint events
        if 'blink' in cat and 'Paint' in name and dur > 0:
            paint_events.append(dur / 1000)
        
        # Layout events
        if 'blink' in cat and ('Layout' in name or 'UpdateLayoutTree' in name) and dur > 0:
            layout_events.append(dur / 1000)
        
        # Script execution
        if name in ['EvaluateScript', 'v8.compile', 'V8.Execute', 'FunctionCall'] and dur > 0:
            script_events.append(dur / 1000)
        
        # Long tasks (> 50ms)
        if name == 'RunTask' and dur > 50000:  # 50ms in microseconds
            long_tasks.append(dur / 1000)
            metrics.long_tasks_count += 1
    
    # Aggregate durations
    metrics.paint_duration = sum(paint_events) if paint_events else 0
    metrics.layout_duration = sum(layout_events) if layout_events else 0
    metrics.script_duration = sum(script_events) if script_events else 0
    metrics.long_tasks_duration = sum(long_tasks) if long_tasks else 0
    
    # Total duration
    if start_time and end_time:
        metrics.total_duration = (end_time - start_time) / 1000
    
    # Calculate Total Blocking Time (sum of blocking portions of long tasks)
    for task_dur in long_tasks:
        if task_dur > 50:
            metrics.total_blocking_time += (task_dur - 50)
    
    print(f"  ✓ FCP: {metrics.first_contentful_paint:.2f}ms")
    print(f"  ✓ LCP: {metrics.largest_contentful_paint:.2f}ms")
    print(f"  ✓ CLS: {metrics.cumulative_layout_shift:.4f}")
    print(f"  ✓ TBT: {metrics.total_blocking_time:.2f}ms")
    print(f"  ✓ Long Tasks: {metrics.long_tasks_count}")
    
    return metrics

def calculate_statistics(values: List[float]) -> Dict[str, float]:
    """Calculate statistical measures"""
    if not values:
        return {'mean': 0, 'median': 0, 'stdev': 0, 'min': 0, 'max': 0}
    
    return {
        'mean': statistics.mean(values),
        'median': statistics.median(values),
        'stdev': statistics.stdev(values) if len(values) > 1 else 0,
        'min': min(values),
        'max': max(values)
    }

def compare_metrics(prod_metrics: List[LoadingMetrics], fix_metrics: List[LoadingMetrics]):
    """Compare production vs fix metrics with statistical analysis"""
    
    print("\n" + "="*80)
    print("📈 STATISTICAL ANALYSIS: PRODUCTION vs FIX")
    print("="*80)
    
    # Metric extractors
    metric_fields = [
        ('First Contentful Paint (ms)', lambda m: m.first_contentful_paint, 2500),
        ('Largest Contentful Paint (ms)', lambda m: m.largest_contentful_paint, 2500),
        ('DOM Content Loaded (ms)', lambda m: m.dom_content_loaded, None),
        ('Load Event (ms)', lambda m: m.load_event, None),
        ('Cumulative Layout Shift', lambda m: m.cumulative_layout_shift, 0.1),
        ('Total Blocking Time (ms)', lambda m: m.total_blocking_time, 300),
        ('Script Duration (ms)', lambda m: m.script_duration, None),
        ('Layout Duration (ms)', lambda m: m.layout_duration, None),
        ('Paint Duration (ms)', lambda m: m.paint_duration, None),
        ('Long Tasks Count', lambda m: m.long_tasks_count, None),
        ('Long Tasks Duration (ms)', lambda m: m.long_tasks_duration, None),
        ('Total Duration (ms)', lambda m: m.total_duration, None),
    ]
    
    for metric_name, extractor, threshold in metric_fields:
        prod_values = [extractor(m) for m in prod_metrics if extractor(m) > 0]
        fix_values = [extractor(m) for m in fix_metrics if extractor(m) > 0]
        
        if not prod_values and not fix_values:
            continue
        
        prod_stats = calculate_statistics(prod_values)
        fix_stats = calculate_statistics(fix_values)
        
        print(f"\n📊 {metric_name}")
        print("─" * 80)
        
        # Production stats
        print(f"  PROD: mean={prod_stats['mean']:.2f}, median={prod_stats['median']:.2f}, "
              f"σ={prod_stats['stdev']:.2f}, min={prod_stats['min']:.2f}, max={prod_stats['max']:.2f}")
        
        # Fix stats
        print(f"  FIX:  mean={fix_stats['mean']:.2f}, median={fix_stats['median']:.2f}, "
              f"σ={fix_stats['stdev']:.2f}, min={fix_stats['min']:.2f}, max={fix_stats['max']:.2f}")
        
        # Calculate improvement
        if prod_stats['mean'] > 0:
            improvement = ((prod_stats['mean'] - fix_stats['mean']) / prod_stats['mean']) * 100
            median_improvement = ((prod_stats['median'] - fix_stats['median']) / prod_stats['median']) * 100
            
            symbol = "✅" if improvement > 0 else "⚠️" if improvement < 0 else "➖"
            print(f"  {symbol} Improvement: {improvement:+.2f}% (mean), {median_improvement:+.2f}% (median)")
            
            # Check against threshold
            if threshold is not None:
                prod_pass = prod_stats['mean'] <= threshold
                fix_pass = fix_stats['mean'] <= threshold
                print(f"  🎯 Threshold: {threshold}")
                print(f"     PROD: {'PASS ✓' if prod_pass else 'FAIL ✗'} ({prod_stats['mean']:.2f})")
                print(f"     FIX:  {'PASS ✓' if fix_pass else 'FAIL ✗'} ({fix_stats['mean']:.2f})")

def main():
    print("🔍 Chrome Performance Trace Analysis")
    print("="*80)
    
    # Find all trace files
    prod_files = sorted(glob.glob('*-prod.json'))
    fix_files = sorted(glob.glob('*-fix.json'))
    
    print(f"\n📁 Found {len(prod_files)} production traces")
    print(f"📁 Found {len(fix_files)} fix traces")
    
    # Parse production traces
    print("\n" + "="*80)
    print("🏭 PRODUCTION TRACES")
    print("="*80)
    prod_metrics = [parse_trace_file(f) for f in prod_files]
    
    # Parse fix traces
    print("\n" + "="*80)
    print("🔧 FIX TRACES")
    print("="*80)
    fix_metrics = [parse_trace_file(f) for f in fix_files]
    
    # Compare
    compare_metrics(prod_metrics, fix_metrics)
    
    # Summary
    print("\n" + "="*80)
    print("📋 SUMMARY")
    print("="*80)
    print(f"Production runs: {len(prod_metrics)}")
    print(f"Fix runs: {len(fix_metrics)}")
    print("\n✅ Analysis complete!")

if __name__ == '__main__':
    main()
