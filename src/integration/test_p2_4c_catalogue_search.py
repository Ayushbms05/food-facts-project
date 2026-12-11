"""Offline SQL contract and mock-pool HTTP tests; no services contacted."""
import unittest
from unittest.mock import MagicMock
from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from psycopg_pool import PoolTimeout
from .catalogue_search import search_statement, page, SearchInputError
from .catalogue_search_api import router

class SearchTests(unittest.TestCase):
    def test_literal(self):
        sql, args = search_statement("milk%_!' OR 1=1 --")
        self.assertNotIn('OR 1=1', sql)
        self.assertEqual(args, ("%milk!%!_!!' OR 1=1 --%",)*2 + (21,))
        self.assertEqual(sql.count('%s'), len(args))
    def test_scopes(self):
        for scope, count in [('all',2),('name',1),('brand',1)]:
            sql, args = search_statement('milk', scope)
            self.assertEqual(sql.count('ILIKE'), count)
            self.assertEqual(args[-1], 21)
            self.assertIn('p.obsolete IS NOT TRUE', sql)
            self.assertIn('barcode_conflicts', sql)
    def test_filters_and_cursor(self):
        sql, args = search_statement('milk', 'name', 1, True, 5, 22)
        self.assertEqual(args, ('%milk%',1,22,6))
        self.assertIn('p.india_tagged IS TRUE', sql)
        self.assertIn('p.record_id > %s', sql)
    def test_invalid(self):
        for q in ('', 'ab', 'a b c', '%__', 'milk\n', 'a'*81):
            with self.subTest(q=q), self.assertRaises(SearchInputError): search_statement(q)
        for kwargs in ({'nova':True},{'limit':51},{'scope':'other'},{'after_id':2**63},{'india_only':1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(SearchInputError): search_statement('milk', **kwargs)
    def test_page(self):
        rows = [{'record_id': i, 'barcode_conflict': i==2} for i in (1,2,3)]
        result = page(rows, 2)
        self.assertEqual(result['next_after_id'], 2)
        self.assertTrue(result['items'][1]['barcode_conflict'])
        self.assertFalse(page(rows[:2],2)['has_more'])
        self.assertIsNone(page([],2)['next_after_id'])
    def test_bad_order(self):
        with self.assertRaises(RuntimeError): page([{'record_id':2},{'record_id':2}],2)

class HttpTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI(); app.include_router(router)
        self.pool = MagicMock(); app.state.pool = self.pool
        self.conn = self.pool.connection.return_value.__enter__.return_value
        self.cur = self.conn.cursor.return_value.__enter__.return_value
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
    def test_success(self):
        self.cur.fetchall.return_value = [{'record_id':5,'barcode_conflict':True},{'record_id':6,'barcode_conflict':False}]
        response = self.client.get('/search/products', params={'q':'milk','limit':1})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['next_after_id'],5)
        self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertTrue(response.json()['items'][0]['barcode_conflict'])
        self.conn.execute.assert_called_once_with("SET LOCAL statement_timeout = '2500ms'")
    def test_invalid(self):
        self.assertEqual(self.client.get('/search/products?q=ab').status_code,400)
        self.assertEqual(self.client.get('/search/products?q=milk&limit=51').status_code,422)
        self.pool.connection.assert_not_called()
    def test_timeout(self):
        self.cur.execute.side_effect = psycopg.errors.QueryCanceled('private detail')
        response = self.client.get('/search/products?q=milk')
        self.assertEqual(response.status_code,503)
        self.assertEqual(response.json(),{'status':'search_timeout'})
    def test_pool_unavailable(self):
        self.pool.connection.side_effect = PoolTimeout('private detail')
        response = self.client.get('/search/products?q=milk')
        self.assertEqual(response.status_code,503)
        self.assertEqual(response.json(),{'status':'database_unavailable'})

if __name__ == '__main__': unittest.main(verbosity=2)
