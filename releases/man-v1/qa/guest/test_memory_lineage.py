"""Regression checks: invalid lineage cannot suppress valid history records.
All writes use the existing test fixture's temporary SQLite database.
"""
import unittest
import test_public_memory
from memory_format import digest

class Lineage(unittest.TestCase):
    def setUp(self):
        self.fixture=test_public_memory.Tests('test_info')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def chain(self):
        f=self.fixture;root=f.add();prior=root;ids=[]
        for _ in range(7):
            prior=f.next(root,prior);ids.append(prior)
        return root,ids

    def test_full_depth(self):
        f=self.fixture;root,ids=self.chain()
        self.assertEqual(f.view.record(ids[-1])['record']['capsule']['revision'],8)
        self.assertEqual({r['id'] for r in f.view.history(root)['items']},set(ids))
        p=f.capsule(revision=9,previous={'id':ids[-1],'sha256':f.view.record(ids[-1])['record']['capsule_sha256']})
        bad=f.add(p,parent=root)
        self.assertEqual(f.req('/api/guest/v1/memory/record/'+bad)[0],404)

    def test_invalid_chain_cannot_poison_valid_cache(self):
        f=self.fixture;root,ids=self.chain();prior=ids[-1]
        last=f.view.record(prior)['record']['capsule_sha256'];bad=[]
        for _ in range(3):
            p=f.capsule(revision=2,previous={'id':prior,'sha256':last})
            prior=f.add(p,parent=root);last=digest(p);bad.append(prior)
        before=f.path.read_bytes()
        page=f.view.history(root)
        self.assertTrue(page['complete'])
        self.assertEqual({r['id'] for r in page['items']},set(ids))
        for ident in bad:
            self.assertEqual(f.req('/api/guest/v1/memory/record/'+ident)[0],404)
        self.assertEqual(f.path.read_bytes(),before)

    def test_bad_chain_paginated_history(self):
        f=self.fixture;root,ids=self.chain();prior=ids[-1]
        last=f.view.record(prior)['record']['capsule_sha256']
        for _ in range(4):
            p=f.capsule(revision=2,previous={'id':prior,'sha256':last})
            prior=f.add(p,parent=root);last=digest(p)
        page=f.view.history(root)
        self.assertFalse(page['complete'])
        self.assertEqual({r['id'] for r in page['items']},set(ids[1:]))
        older=f.view.history(root,before=page['next_cursor'])
        self.assertTrue(older['complete'])
        self.assertEqual({r['id'] for r in older['items']},{ids[0]})

    def test_hidden_valid_ancestor_still_excludes_descendants(self):
        f=self.fixture;root,ids=self.chain()
        f.trial.operator_moderate(ids[2],'reject')
        self.assertEqual({r['id'] for r in f.view.history(root)['items']},set(ids[:2]))
        self.assertEqual(f.req('/api/guest/v1/memory/record/'+ids[-1])[0],404)

if __name__=='__main__':unittest.main(verbosity=2)
