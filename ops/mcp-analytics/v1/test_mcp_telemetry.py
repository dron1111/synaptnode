import asyncio
import contextlib
import io
import unittest
from types import SimpleNamespace
from mcp import types
from mcp_telemetry import instrument_handler, emit, duration_bucket, category, PREFIX, test_category

def server(ua=None, absent=False):
    request=None if absent else SimpleNamespace(headers={} if ua is None else {"user-agent":ua})
    return SimpleNamespace(get_context=lambda:SimpleNamespace(request_context=SimpleNamespace(request=request)))
def request(name="get_public_links"):
    return SimpleNamespace(params=SimpleNamespace(name=name,arguments={"query":"private-placeholder"}))
def result(error=False):
    return types.ServerResult(types.CallToolResult(content=[],isError=error))

class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_result_unchanged(self):
        expected=result();records=[]
        async def original(req):return expected
        wrapper=instrument_handler(server("SynaptNode-Stats-Test/unit"),original,lambda *v:records.append(v))
        self.assertIs(await wrapper(request()),expected)
        self.assertEqual(records[0][:3],("get_public_links","ok","test"))
    async def test_error_result(self):
        records=[]
        async def original(req):return result(True)
        await instrument_handler(server("ordinary-client"),original,lambda *v:records.append(v))(request())
        self.assertEqual(records[0][:3],("get_public_links","error","unlabelled"))
    async def test_exception_preserved(self):
        records=[]
        async def original(req):raise ValueError("private-placeholder")
        with self.assertRaisesRegex(ValueError,"private-placeholder"):
            await instrument_handler(server(),original,lambda *v:records.append(v))(request())
        self.assertEqual(records[0][1],"error")
        self.assertNotIn("private-placeholder",str(records))
    async def test_cancellation(self):
        records=[]
        async def original(req):raise asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await instrument_handler(server(),original,lambda *v:records.append(v))(request())
        self.assertEqual(records[0][1],"interrupted")
    async def test_unknown_tool_redacted(self):
        records=[]
        async def original(req):return result(True)
        await instrument_handler(server(),original,lambda *v:records.append(v))(request("private-placeholder"))
        self.assertEqual(records[0][0],"unknown")
        self.assertNotIn("private-placeholder",str(records))
    async def test_metric_failure_does_not_change_return(self):
        expected=result()
        async def original(req):return expected
        def broken(*a):raise OSError()
        self.assertIs(await instrument_handler(server(),original,broken)(request()),expected)
    async def test_missing_context(self):
        self.assertEqual(test_category(server(absent=True)),"unknown")
        self.assertEqual(test_category(server()),"unlabelled")
        self.assertEqual(test_category(server("SYNAPTNODE-STATS-TEST")),"test")
    async def test_duration_buckets(self):
        self.assertEqual([duration_bucket(n) for n in (0,.01,.1,1,5)],["lt10ms","lt100ms","lt1s","lt5s","ge5s"])
    async def test_output_allowlists(self):
        b=io.StringIO()
        with contextlib.redirect_stdout(b):
            emit("get_public_links","ok","test","lt10ms")
            emit("arbitrary-name","ok","test","lt10ms")
        self.assertEqual(b.getvalue(),PREFIX+" get_public_links ok test lt10ms\n")
    async def test_unknown_response(self):
        records=[]
        async def original(req):return object()
        await instrument_handler(server(),original,lambda *v:records.append(v))(request())
        self.assertEqual(records[0][1],"unknown")
if __name__=="__main__":unittest.main(verbosity=2)
