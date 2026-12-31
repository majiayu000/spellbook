#!/usr/bin/env python3
"""Read a repo's commits in a time window and lay them out as lanes: the main line in lane 0,
every side branch on its own lane while it is open, forks and merges kept as edges.

usage: lanes.py <repo> --since "2026-11-01 20:00" --until "2026-11-02 06:00" [--branch main] [--max 400] > night.json
Read-only git. Output is JSON: commits (x order, lane, parents as x indexes, labels) and segments.
"""
import argparse, json, os, re, subprocess, sys
from datetime import datetime
from heapq import nlargest

def git(repo, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
    return subprocess.run(['git', '-C', repo, *args], capture_output=True, text=True, check=True, env=env).stdout

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('repo'); ap.add_argument('--since', required=True); ap.add_argument('--until', required=True)
    ap.add_argument('--branch', default=None, help='main line (default: current branch)')
    ap.add_argument('--max', type=int, default=400, help='keep at most this many commits (newest)')
    a = ap.parse_args()
    if a.max <= 0: ap.error('--max must be a positive integer')
    branch = a.branch or git(a.repo, 'rev-parse', '--abbrev-ref', 'HEAD').strip()
    # branches, remote branches, tags and HEAD; --all would also pull in refs/stash and refs/notes
    # Filter by committer time without stopping at an old tip: its parents
    # can still be in the window after a clock change or history rewrite.
    since = f'--since-as-filter={a.since}'
    raw = git(a.repo, 'log', '--branches', '--remotes', '--tags', 'HEAD', since, f'--until={a.until}', '--topo-order', '--reverse', '-z',
              '--format=%H%x09%P%x09%ct%x09%s')
    # Commit subjects can contain Unicode line separators. Only Git's NUL
    # terminator marks a new record; tabs after the third field are subject text.
    rows = [record.split('\t', 3) for record in raw.split('\0') if record]
    if not rows:
        sys.exit(f'no commits between {a.since} and {a.until}')
    # Topo order groups branches. Select by committer time, breaking ties by
    # the original index, then restore topo order for first-parent segments.
    if len(rows) > a.max:
        newest = nlargest(a.max, ((int(r[2]), i) for i, r in enumerate(rows)))
        rows = [rows[i] for i in sorted(i for _, i in newest)]
    fp = set(git(a.repo, 'rev-list', '--first-parent', branch, since, f'--until={a.until}').split())
    topo = {r[0]: i for i, r in enumerate(rows)}
    cs = [{'h': h, 'p': p.split(), 'ts': int(ts), 's': s, 'main': h in fp} for h, p, ts, s in rows]
    if not any(c['main'] for c in cs):      # window is all side work: treat the longest first-parent chain as main
        # Rows still have parents before children (even after --max).
        # Use only first parents. For tied lengths, keep the first tip
        # in this same topological order.
        length = {}
        for c in cs:
            parent = c['p'][0] if c['p'] else None
            length[c['h']] = 1 + length.get(parent, 0)
        tip = max(length, key=length.get)
        while tip in topo:
            c = cs[topo[tip]]
            c['main'] = True
            tip = c['p'][0] if c['p'] else None
    cs.sort(key=lambda c: (c['ts'], topo[c['h']]))
    X = {c['h']: i for i, c in enumerate(cs)}
    # side segments: chains of non-main commits along first parents
    seg, segs = {}, []
    for c in sorted(cs, key=lambda c: topo[c['h']]):
        if c['main']: continue
        p0 = c['p'][0] if c['p'] else None
        if p0 in seg and segs[seg[p0]]['last'] == p0: sid = seg[p0]
        else: sid = len(segs); segs.append({'commits': [], 'fork': p0, 'last': None, 'name': None})
        seg[c['h']] = sid; segs[sid]['commits'].append(c['h']); segs[sid]['last'] = c['h']
    # A merge can take an earlier commit while work continues on the same segment.
    merge_xs = [[] for _ in segs]
    for c in cs:
        for parent in c['p'][1:]:
            if parent in seg:
                merge_xs[seg[parent]].append(X[c['h']])
    for sid, sg in enumerate(segs):
        xs = [X[h] for h in sg['commits']]
        # X follows committer time: the fork or merge can appear on either
        # side of the branch's own commits after a rebase or clock change.
        xs.append(X[sg['fork']] if sg['fork'] in X else min(xs) - 1)
        xs.extend(merge_xs[sid])
        sg['span'] = (min(xs), max(xs))
    occupied = {}
    for i in sorted(range(len(segs)), key=lambda i: segs[i]['span'][0]):
        s0, s1 = segs[i]['span']
        L, n = None, 1
        while L is None:
            for cand in (n, -n):
                if all(not (s0 <= e and s <= s1) for s, e in occupied.get(cand, [])): L = cand; break
            n += 1
        occupied.setdefault(L, []).append((s0, s1)); segs[i]['lane'] = L
    for c in cs:
        m = re.match(r"Merge (?:remote-tracking )?branch '([^']+)'(?: into (\S+))?", c['s'])
        if not m or len(c['p']) != 2: continue
        src, dst = m.group(1), m.group(2)
        if c['h'] in seg and dst: segs[seg[c['h']]]['name'] = dst
        if c['p'][1] in seg: segs[seg[c['p'][1]]]['name'] = src
    span_h = (cs[-1]['ts'] - cs[0]['ts']) / 3600
    fmt = '%H:%M' if span_h < 20 else '%m-%d %H:%M'
    out = []
    for c in cs:
        s, merge = c['s'], len(c['p']) > 1
        typ = 'merge' if merge else ((re.match(r'^(\w+)(\(|:)', s) or [None, 'commit'])[1])
        label = '合并' if merge else re.sub(r'^\w+(\([^)]*\))?!?:\s*', '', s)
        label = re.split(r'[：，。;；]', label)[0][:40]
        out.append({'h': c['h'][:8], 't': datetime.fromtimestamp(c['ts']).strftime(fmt), 'x': X[c['h']],
                    'lane': 0 if c['main'] else segs[seg[c['h']]]['lane'], 'merge': merge, 'type': typ,
                    'label': label, 'p': [X[q] for q in c['p'] if q in X]})
    t0 = datetime.fromtimestamp(cs[0]['ts']); t1 = datetime.fromtimestamp(cs[-1]['ts'])
    try: url = git(a.repo, 'remote', 'get-url', 'origin').strip()
    except subprocess.CalledProcessError: url = ''
    repo_name = re.sub(r'\.git$', '', url.rstrip('/').split('/')[-1]) if url else os.path.basename(git(a.repo, 'rev-parse', '--show-toplevel').strip())
    json.dump({'repo': repo_name, 'branch': branch,
               'from': t0.strftime('%m-%d %H:%M'), 'to': t1.strftime('%m-%d %H:%M'), 'hours': round(span_h, 1),
               'commits': out, 'merges': sum(c['merge'] for c in out),
               'segments': [{'lane': sg['lane'], 'span': sg['span'], 'n': len(sg['commits']), 'name': sg['name']} for sg in segs]},
              sys.stdout, ensure_ascii=False)

if __name__ == '__main__':
    main()
