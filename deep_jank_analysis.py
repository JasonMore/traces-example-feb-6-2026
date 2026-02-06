#!/usr/bin/env python3
"""
Deep Dive Jank Analysis - Frame-by-Frame Breakdown
Identifies specific rendering pipeline bottlenecks
"""

import json
from collections import defaultdict
from pathlib import Path

def analyze_rendering_pipeline(filepath: str):
    """Analyze rendering pipeline for jank root causes"""
    print(f"\n{'='*80}")
    print(f"🔬 DEEP DIVE: {Path(filepath).stem}")
    print(f"{'='*80}")
    
    with open(filepath, 'r') as f:
        data = json.load(f)
    
    trace_events = data.get('traceEvents', [])
    
    # Track expensive operations
    expensive_scripts = []
    expensive_layouts = []
    expensive_composites = []
    forced_layouts = []
    
    # Track main thread blocking
    main_thread_blocks = []
    
    # Animation frame callbacks
    raf_callbacks = []
    
    for event in trace_events:
        name = event.get('name', '')
        dur = event.get('dur', 0)
        ts = event.get('ts', 0)
        cat = event.get('cat', '')
        args = event.get('args', {})
        
        # Expensive script execution (>50ms)
        if name in ['EvaluateScript', 'FunctionCall', 'V8.Execute']:
            if dur > 50000:  # >50ms
                expensive_scripts.append({
                    'name': name,
                    'duration': dur / 1000,
                    'script': args.get('data', {}).get('url', 'unknown'),
                    'function': args.get('data', {}).get('functionName', 'anonymous')
                })
        
        # Expensive layouts (>16ms)
        if name in ['Layout', 'UpdateLayoutTree']:
            if dur > 16000:  # >16ms
                expensive_layouts.append({
                    'name': name,
                    'duration': dur / 1000,
                    'timestamp': ts
                })
        
        # Forced synchronous layouts (layout thrashing)
        if name == 'Layout' and 'beginData' in args:
            stack = args.get('beginData', {}).get('stackTrace', [])
            if stack:
                forced_layouts.append({
                    'duration': dur / 1000,
                    'stack': stack[:3]  # Top 3 frames
                })
        
        # Expensive compositing
        if 'Composite' in name or name == 'CompositeLayers':
            if dur > 16000:
                expensive_composites.append({
                    'name': name,
                    'duration': dur / 1000
                })
        
        # Request Animation Frame callbacks
        if name == 'RequestAnimationFrame' or name == 'FireAnimationFrame':
            if dur > 16000:
                raf_callbacks.append({
                    'duration': dur / 1000,
                    'timestamp': ts
                })
        
        # Main thread long tasks
        if name in ['RunTask', 'ThreadControllerImpl::DoWork']:
            if dur > 50000:
                main_thread_blocks.append({
                    'duration': dur / 1000,
                    'timestamp': ts
                })
    
    # Report findings
    print("\n⚠️  RENDERING BOTTLENECKS")
    print("─" * 80)
    
    if expensive_scripts:
        print(f"\n🔴 EXPENSIVE SCRIPTS (>{50}ms): {len(expensive_scripts)} found")
        print("   Top offenders:")
        expensive_scripts.sort(key=lambda x: x['duration'], reverse=True)
        for i, script in enumerate(expensive_scripts[:5], 1):
            func = script['function'][:50] if script['function'] != 'anonymous' else 'anonymous'
            print(f"   {i}. {script['duration']:.1f}ms - {func}")
    
    if expensive_layouts:
        print(f"\n🟡 EXPENSIVE LAYOUTS (>{16}ms): {len(expensive_layouts)} found")
        total_layout_time = sum(l['duration'] for l in expensive_layouts)
        avg_layout_time = total_layout_time / len(expensive_layouts)
        print(f"   Total: {total_layout_time:.1f}ms | Average: {avg_layout_time:.1f}ms")
        print("   Top offenders:")
        expensive_layouts.sort(key=lambda x: x['duration'], reverse=True)
        for i, layout in enumerate(expensive_layouts[:5], 1):
            print(f"   {i}. {layout['duration']:.1f}ms - {layout['name']}")
    
    if forced_layouts:
        print(f"\n🟠 FORCED SYNCHRONOUS LAYOUTS (Layout Thrashing): {len(forced_layouts)} found")
        print(f"   ⚠️  These cause pipeline stalls and force immediate reflow")
        total_forced = sum(l['duration'] for l in forced_layouts)
        print(f"   Total time: {total_forced:.1f}ms")
    
    if expensive_composites:
        print(f"\n🟣 EXPENSIVE COMPOSITING (>{16}ms): {len(expensive_composites)} found")
        for i, comp in enumerate(expensive_composites[:5], 1):
            print(f"   {i}. {comp['duration']:.1f}ms - {comp['name']}")
    
    if main_thread_blocks:
        print(f"\n🔴 MAIN THREAD BLOCKS (>{50}ms): {len(main_thread_blocks)} found")
        total_block_time = sum(b['duration'] for b in main_thread_blocks)
        avg_block_time = total_block_time / len(main_thread_blocks)
        max_block = max(b['duration'] for b in main_thread_blocks)
        print(f"   Total blocking: {total_block_time:.1f}ms")
        print(f"   Average block: {avg_block_time:.1f}ms")
        print(f"   Max block: {max_block:.1f}ms")
        print(f"   ⚠️  These prevent the browser from responding to user input")
    
    if raf_callbacks:
        print(f"\n🟡 SLOW RAF CALLBACKS (>{16}ms): {len(raf_callbacks)} found")
        for i, raf in enumerate(raf_callbacks[:5], 1):
            print(f"   {i}. {raf['duration']:.1f}ms")
    
    # Calculate jank score
    print("\n" + "─" * 80)
    print("🎯 JANK SCORE BREAKDOWN")
    print("─" * 80)
    
    jank_contributors = {
        'Expensive Scripts': len(expensive_scripts),
        'Expensive Layouts': len(expensive_layouts),
        'Forced Layouts': len(forced_layouts),
        'Expensive Composites': len(expensive_composites),
        'Main Thread Blocks': len(main_thread_blocks),
        'Slow RAF Callbacks': len(raf_callbacks)
    }
    
    total_issues = sum(jank_contributors.values())
    
    for contributor, count in jank_contributors.items():
        if count > 0:
            percentage = (count / total_issues * 100) if total_issues else 0
            bar = '█' * int(percentage / 5)
            print(f"{contributor:<25} {count:>3} {'|' + bar:<20} {percentage:>5.1f}%")
    
    return {
        'expensive_scripts': len(expensive_scripts),
        'expensive_layouts': len(expensive_layouts),
        'forced_layouts': len(forced_layouts),
        'main_thread_blocks': len(main_thread_blocks),
        'total_jank_contributors': total_issues
    }

def compare_jank_causes():
    """Compare jank causes between prod and fix"""
    print("\n" + "="*80)
    print("🔬 SCROLLING JANK ROOT CAUSE ANALYSIS")
    print("="*80)
    
    prod_results = analyze_rendering_pipeline('Trace-20260206T131156-prod-scrolling.json')
    fix_results = analyze_rendering_pipeline('Trace-20260206T131222-fix-scrolling.json')
    
    print("\n" + "="*80)
    print("📊 COMPARATIVE SUMMARY")
    print("="*80)
    
    comparison = [
        ('Expensive Scripts (>50ms)', prod_results['expensive_scripts'], fix_results['expensive_scripts']),
        ('Expensive Layouts (>16ms)', prod_results['expensive_layouts'], fix_results['expensive_layouts']),
        ('Forced Layouts (thrashing)', prod_results['forced_layouts'], fix_results['forced_layouts']),
        ('Main Thread Blocks (>50ms)', prod_results['main_thread_blocks'], fix_results['main_thread_blocks']),
        ('Total Jank Contributors', prod_results['total_jank_contributors'], fix_results['total_jank_contributors']),
    ]
    
    print(f"\n{'Issue Type':<30} {'Production':<15} {'Fix':<15} {'Change':<15}")
    print("─" * 80)
    
    for name, prod, fix in comparison:
        prod_str = f"{prod}"
        fix_str = f"{fix}"
        
        if prod > 0:
            change = ((fix - prod) / prod) * 100
            symbol = "✅" if change < 0 else "⚠️" if change > 0 else "➖"
            change_str = f"{symbol} {change:+.1f}%"
        else:
            change_str = "N/A" if fix == 0 else "⚠️ NEW"
        
        print(f"{name:<30} {prod_str:<15} {fix_str:<15} {change_str:<15}")
    
    # Recommendations
    print("\n" + "="*80)
    print("💡 RECOMMENDATIONS TO REDUCE JANK")
    print("="*80)
    
    print("\n🔴 HIGH PRIORITY:")
    print("  1. Reduce main thread blocking")
    print("     • Break up long tasks into smaller chunks (<50ms)")
    print("     • Use requestIdleCallback for non-critical work")
    print("     • Consider Web Workers for heavy computation")
    
    print("\n  2. Optimize layout operations")
    print("     • Batch DOM reads and writes to avoid layout thrashing")
    print("     • Use CSS transforms instead of layout properties during scroll")
    print("     • Avoid forced synchronous layouts")
    
    print("\n🟡 MEDIUM PRIORITY:")
    print("  3. Optimize JavaScript execution")
    print("     • Defer non-critical scripts")
    print("     • Use passive event listeners for scroll")
    print("     • Debounce/throttle scroll handlers")
    
    print("\n  4. Use GPU compositing")
    print("     • Apply will-change: transform to scrolling elements")
    print("     • Use transform: translateZ(0) for compositing layers")
    print("     • Limit number of compositing layers")
    
    print("\n🟢 BEST PRACTICES:")
    print("  5. Monitor with Performance API")
    print("     • Track Long Tasks API")
    print("     • Monitor FID (First Input Delay)")
    print("     • Use PerformanceObserver for INP (Interaction to Next Paint)")

if __name__ == '__main__':
    compare_jank_causes()
    print("\n✅ Deep dive analysis complete!")
