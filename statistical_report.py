#!/usr/bin/env python3
"""
Enhanced Statistical Analysis with Hypothesis Testing
"""

import json
import glob
from pathlib import Path
import statistics
from scipy import stats
import numpy as np

def load_metrics(file_pattern):
    """Load basic metrics from trace files"""
    files = sorted(glob.glob(file_pattern))
    metrics = {
        'fcp': [], 'lcp': [], 'tbt': [], 'cls': [],
        'script': [], 'layout': [], 'long_tasks': []
    }
    
    for filepath in files:
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        trace_events = data.get('traceEvents', [])
        
        fcp, lcp, tbt, cls = 0, 0, 0, 0
        script_dur, layout_dur = 0, 0
        long_tasks = []
        
        for event in trace_events:
            name = event.get('name', '')
            cat = event.get('cat', '')
            dur = event.get('dur', 0)
            ts = event.get('ts', 0)
            
            if name == 'firstContentfulPaint':
                fcp = ts / 1000
            elif name == 'largestContentfulPaint::Candidate':
                lcp = ts / 1000
            elif name == 'LayoutShift' and 'score' in event.get('args', {}):
                cls += event['args'].get('score', 0)
            elif name in ['EvaluateScript', 'v8.compile', 'V8.Execute', 'FunctionCall'] and dur > 0:
                script_dur += dur / 1000
            elif 'blink' in cat and ('Layout' in name or 'UpdateLayoutTree' in name) and dur > 0:
                layout_dur += dur / 1000
            elif name == 'RunTask' and dur > 50000:
                long_tasks.append(dur / 1000)
        
        for task_dur in long_tasks:
            if task_dur > 50:
                tbt += (task_dur - 50)
        
        if fcp > 0:
            metrics['fcp'].append(fcp)
            metrics['lcp'].append(lcp)
            metrics['tbt'].append(tbt)
            metrics['cls'].append(cls)
            metrics['script'].append(script_dur)
            metrics['layout'].append(layout_dur)
            metrics['long_tasks'].append(len(long_tasks))
    
    return metrics

def t_test_analysis(prod_values, fix_values, metric_name):
    """Perform t-test and report results"""
    if len(prod_values) < 2 or len(fix_values) < 2:
        return None
    
    # Welch's t-test (doesn't assume equal variance)
    t_stat, p_value = stats.ttest_ind(prod_values, fix_values, equal_var=False)
    
    # Effect size (Cohen's d)
    pooled_std = np.sqrt((np.std(prod_values, ddof=1)**2 + np.std(fix_values, ddof=1)**2) / 2)
    if pooled_std > 0:
        cohens_d = (np.mean(prod_values) - np.mean(fix_values)) / pooled_std
    else:
        cohens_d = 0
    
    return {
        't_statistic': t_stat,
        'p_value': p_value,
        'cohens_d': cohens_d,
        'significant': p_value < 0.05
    }

def main():
    print("🔬 ADVANCED STATISTICAL ANALYSIS")
    print("="*80)
    
    # Load data
    prod_metrics = load_metrics('*-prod.json')
    fix_metrics = load_metrics('*-fix.json')
    
    metrics_to_test = [
        ('First Contentful Paint (ms)', 'fcp', False),
        ('Largest Contentful Paint (ms)', 'lcp', False),
        ('Total Blocking Time (ms)', 'tbt', False),
        ('Cumulative Layout Shift', 'cls', False),
        ('Script Duration (ms)', 'script', False),
        ('Layout Duration (ms)', 'layout', False),
        ('Long Tasks Count', 'long_tasks', False),
    ]
    
    print("\n📊 HYPOTHESIS TESTING (Welch's t-test)")
    print("="*80)
    print("H0: No significant difference between PROD and FIX")
    print("H1: Significant difference exists (α = 0.05)")
    print("="*80)
    
    results = []
    
    for metric_name, key, _ in metrics_to_test:
        prod_vals = prod_metrics[key]
        fix_vals = fix_metrics[key]
        
        if not prod_vals or not fix_vals:
            continue
        
        prod_mean = np.mean(prod_vals)
        fix_mean = np.mean(fix_vals)
        improvement = ((prod_mean - fix_mean) / prod_mean * 100) if prod_mean != 0 else 0
        
        test_result = t_test_analysis(prod_vals, fix_vals, metric_name)
        
        if test_result:
            print(f"\n📈 {metric_name}")
            print("─" * 80)
            print(f"  Production: {prod_mean:.2f} (n={len(prod_vals)})")
            print(f"  Fix:        {fix_mean:.2f} (n={len(fix_vals)})")
            print(f"  Δ Change:   {improvement:+.2f}%")
            print(f"  t-statistic: {test_result['t_statistic']:.4f}")
            print(f"  p-value:     {test_result['p_value']:.4f}")
            print(f"  Cohen's d:   {test_result['cohens_d']:.4f} ", end="")
            
            # Interpret effect size
            abs_d = abs(test_result['cohens_d'])
            if abs_d < 0.2:
                effect = "negligible"
            elif abs_d < 0.5:
                effect = "small"
            elif abs_d < 0.8:
                effect = "medium"
            else:
                effect = "large"
            print(f"({effect} effect)")
            
            if test_result['significant']:
                print(f"  ✅ SIGNIFICANT (p < 0.05) - Reject H0")
            else:
                print(f"  ❌ NOT SIGNIFICANT (p ≥ 0.05) - Fail to reject H0")
            
            results.append({
                'metric': metric_name,
                'improvement': improvement,
                'significant': test_result['significant'],
                'p_value': test_result['p_value'],
                'effect_size': effect
            })
    
    # Summary
    print("\n" + "="*80)
    print("📋 EXECUTIVE SUMMARY")
    print("="*80)
    
    significant_improvements = [r for r in results if r['significant'] and r['improvement'] > 0]
    significant_regressions = [r for r in results if r['significant'] and r['improvement'] < 0]
    
    print(f"\n✅ Statistically Significant Improvements: {len(significant_improvements)}")
    for r in significant_improvements:
        print(f"   • {r['metric']}: {r['improvement']:+.2f}% (p={r['p_value']:.4f}, {r['effect_size']} effect)")
    
    print(f"\n⚠️  Statistically Significant Regressions: {len(significant_regressions)}")
    for r in significant_regressions:
        print(f"   • {r['metric']}: {r['improvement']:+.2f}% (p={r['p_value']:.4f}, {r['effect_size']} effect)")
    
    print(f"\n➖ Non-Significant Changes: {len(results) - len(significant_improvements) - len(significant_regressions)}")
    
    # Core Web Vitals Summary
    print("\n" + "="*80)
    print("🎯 CORE WEB VITALS ASSESSMENT")
    print("="*80)
    
    cwv_metrics = {
        'LCP': (prod_metrics['lcp'], fix_metrics['lcp'], 2500),
        'TBT': (prod_metrics['tbt'], fix_metrics['tbt'], 300),
        'CLS': (prod_metrics['cls'], fix_metrics['cls'], 0.1),
    }
    
    for name, (prod, fix, threshold) in cwv_metrics.items():
        prod_avg = np.mean(prod)
        fix_avg = np.mean(fix)
        
        prod_pass = "✓ PASS" if prod_avg <= threshold else "✗ FAIL"
        fix_pass = "✓ PASS" if fix_avg <= threshold else "✗ FAIL"
        
        print(f"\n{name} (threshold: {threshold})")
        print(f"  PROD: {prod_avg:.2f} {prod_pass}")
        print(f"  FIX:  {fix_avg:.2f} {fix_pass}")

if __name__ == '__main__':
    try:
        import scipy
        main()
    except ImportError:
        print("⚠️  scipy not installed. Installing...")
        import subprocess
        subprocess.run(['pip3', 'install', 'scipy', 'numpy'], check=True)
        main()
