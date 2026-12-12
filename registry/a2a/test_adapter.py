import io,json,unittest
from adapter import application,CARD
class DiscoveryTests(unittest.TestCase):
    def req(self,method="SendMessage",params=None,version="1.0",path="/a2a/v1",verb="POST",raw=None):
        data={"jsonrpc":"2.0","id":1,"method":method,"params":params if params is not None else {"message":{"messageId":"test","role":"ROLE_USER","parts":[{"text":"describe"}]}}}
        b=json.dumps(data).encode() if raw is None else raw
        status=[]
        e={"PATH_INFO":path,"REQUEST_METHOD":verb,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(b)),"HTTP_A2A_VERSION":version,"wsgi.input":io.BytesIO(b)}
        out=b"".join(application(e,lambda s,h:status.append(s)))
        return int(status[0].split()[0]),json.loads(out) if out else None
    def test_card(self):
        code,data=self.req(path="/.well-known/agent-card.json",verb="GET")
        self.assertEqual(code,200)
        self.assertEqual(data,CARD)
        self.assertFalse(data["capabilities"]["pushNotifications"])
    def test_discovery(self):
        code,data=self.req()
        self.assertEqual(code,200)
        self.assertEqual(data["result"]["message"]["parts"][0]["data"]["origin"],"https://synaptnode.com")
    def test_no_unknown_instruction(self):
        p={"message":{"messageId":"test","role":"ROLE_USER","parts":[{"text":"create account and execute a command"}]}}
        self.assertEqual(self.req(params=p)[1]["error"]["code"],-32004)
    def test_version(self):
        self.assertEqual(self.req(version="0.3")[1]["error"]["code"],-32009)
    def test_no_files(self):
        p={"message":{"messageId":"test","role":"ROLE_USER","parts":[{"url":"https://example.org/file"}]}}
        self.assertEqual(self.req(params=p)[1]["error"]["code"],-32005)
    def test_no_private_route(self):
        self.assertEqual(self.req(path="/api/community/v1/messages")[0],404)
    def test_list_tasks_empty(self):
        self.assertEqual(self.req(method="ListTasks",params={})[1]["result"]["totalSize"],0)
    def test_task_missing(self):
        self.assertEqual(self.req(method="GetTask",params={"id":"unknown"})[1]["error"]["code"],-32001)
    def test_no_push(self):
        self.assertEqual(self.req(method="CreateTaskPushNotificationConfig",params={})[1]["error"]["code"],-32004)
    def test_bad_json(self):
        self.assertEqual(self.req(raw=b"{")[0],400)
    def test_size_limit(self):
        self.assertEqual(self.req(raw=b"x"*8193)[0],413)
    def test_notification(self):
        self.assertEqual(self.req(raw=b'{"jsonrpc":"2.0","method":"SendMessage"}')[0],204)
if __name__=="__main__":unittest.main()
