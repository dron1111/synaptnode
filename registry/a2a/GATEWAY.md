# SynaptGateway V1 — A2A navigation candidate

Extend the existing A2A 1.0 discovery endpoint, not a separate web application. Send `route research tasks`, `route статистика трафика`, or `route /academy/ru/evidence.html` in the same one-part SendMessage request used by describe. The reply is a JSON navigation result, not a Task. Existing discovery methods and errors remain unchanged.

The gateway reads only the fixed local public page directory, validates the path membership and optional live capability groups, and uses the existing client navigation matcher. The packaged runtime includes the exact shared `clients/machine-discovery-v1/navigation.py` as a sibling of adapter.py and gateway.py. No outbound network, model calls, filesystem writes, arbitrary paths or tool invocation in the request handler. If SynaptCapabilities is not installed, the result explicitly reports client_navigation_hints. A malformed/unavailable directory returns a bounded A2A error, not invented links.

Repository tests (package with the shared matcher):
```sh
cd registry/a2a
PYTHONPATH=../../clients/machine-discovery-v1 python3 -B -m unittest -v test_adapter test_gateway
```

This candidate is not an announcement of a deployed skill. Deploy only the exact reviewed candidate after preimage verification and isolated tests, then verify the public A2A responses. Keep the existing service and endpoints; no new process or database is required.
