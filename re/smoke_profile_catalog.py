"""Profile/catalog regressions; optional read-only real snapshot HTTP acceptance."""
import argparse
import json
from urllib.request import urlopen

from smoke_engine import engine
from tempfile import TemporaryDirectory


def main():
    from yinyangdai_engine.routers.profile import _task_rows
    from yinyangdai_engine import scoring
    rows = {row['no']: row for row in _task_rows('daily', {'daily': {
        'rewardOnly': {'rewardClaimed': False},
        'completed': {'completed': True, 'rewardClaimed': False},
        'counter': {'current': 3, 'limit': 3},
        'unknownEntry': {'entries': [{'finished': True}, {'finished': None}]},
        'incompleteEntry': {'entries': [{'finished': False}, {'finished': None}]},
    }})}
    assert rows['rewardOnly']['done'] is None and not rows['rewardOnly']['known']
    assert rows['completed']['done'] is True and rows['completed']['reward_claimed'] is False
    assert rows['counter']['done'] is None and rows['counter']['progress']['current'] == 3
    assert rows['unknownEntry']['done'] is None
    assert rows['incompleteEntry']['done'] is False
    assert rows['unknownEntry']['progress']['unknown'] == 1
    for standard in scoring.standards():
        for rule in standard['rules']:
            selector = rule.get('selector') or {}
            if selector.get('level'):
                row = {'star': 6, 'level': 15, 'slot': 2, 'set': '', 'main_attr': '速度', 'sub_attrs': []}
                if 15 not in selector['level']:
                    assert not scoring.matches(row, selector)
    with TemporaryDirectory(prefix='yinyangdai-profile-') as directory, engine(directory) as req:
        for cid in ('profile-a', 'profile-b'):
            req('/characters/snapshots/import', method='POST', body={'data': {
                'character': {'id': cid, 'name': cid},
                'tasks_weekly': [{'no': 'manual', 'title': 'manual', 'done': False}],
            }})
        req('/tasks/toggle?char_id=profile-a', method='POST', body={'scope': 'weekly', 'no': 'manual', 'done': True})
        assert req('/tasks/weekly?char_id=profile-a')['items'][0]['manual_done'] is True
        assert req('/tasks/weekly?char_id=profile-b')['items'][0]['done'] is False
        assert req('/catalog/shikigami?char_id=profile-a')['profile'] == 'profile-a'
        assert req('/catalog/shikigami?char_id=profile-b')['profile'] == 'profile-b'
        assert req('/profile/overview?char_id=profile-a')['profile']['id'] == 'profile-a'
    from yinyangdai_engine import library
    assert library.collection_image_url('/collection-images/battle-1510000.webp')
    assert library.collection_image_url('/collection-images/skin-900398.webp') == ''
    assert library.collection_image_url('/collection-images/../reference.json') == ''
    print('OK: completion/reward/counter/unknown semantics, strict scoring selectors, weekly manual isolation, '
          'collection image packaging')


def real(base, cid):
    import os
    from urllib.request import Request
    token = os.environ.get('YINYANGDAI_ENGINE_TOKEN', '')

    def get(path):
        separator = '&' if '?' in path else '?'
        request = Request(f'{base}{path}{separator}char_id={cid}', headers={'X-Engine-Token': token} if token else {})
        with urlopen(request, timeout=60) as response:
            return json.load(response)
    overview = get('/profile/overview')
    assert overview['profile']['id'] == cid
    assert overview['souls']['total'] > 0
    assert overview['shikigami']['total'] > 0
    presets = get('/profile/equip-presets')
    assert presets['total'] == overview['equip_presets']
    members = get('/profile/guild')
    assert len(members['members']) > 0
    book = get('/catalog/shikigami')
    assert sum(row['owned']['count'] for row in book['items']) == overview['shikigami']['total']
    owned = next(row for row in book['items'] if row['owned']['count'])
    detail = get('/catalog/shikigami/' + owned['id'])
    assert len(detail['owned']['instances']) == owned['owned']['count']
    evaluation = get('/souls/evaluation')
    assert evaluation['approximate'] is False
    assert '内置御魂评分算法' in evaluation['method']
    assert sum(evaluation['counts'].values()) == evaluation['total']
    cards, collections = get('/catalog/realm-cards'), get('/catalog/collections?limit=3000')
    lineups, bounty, tasks = get('/catalog/lineups'), get('/catalog/bounty'), get('/tasks/daily')
    assert lineups['entries'] and bounty['stages'] and tasks['items']
    assert collections['total'] >= 2000 and any(row.get('image') for row in collections['items'])
    assert get('/catalog/collections?owned=false')['total'] >= 2000
    print(json.dumps({'profile': cid, 'souls': overview['souls']['total'], 'shikigami': overview['shikigami']['total'],
                      'presets': presets['total'], 'members': len(members['members']), 'catalog': book['total'],
                      'cards': cards['total'], 'collections': collections['total'], 'lineups': lineups['total'],
                      'bounty_stages': len(bounty['stages']), 'evaluation': evaluation}, ensure_ascii=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base')
    parser.add_argument('--character', default='104557217')
    args = parser.parse_args()
    real(args.base, args.character) if args.base else main()
