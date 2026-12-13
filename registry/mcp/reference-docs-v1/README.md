# Reference documents in MCP editorial search — candidate v1

Status: offline candidate, not deployed. Base commit: 8d3f217e498a9112f401fbf9b7f712096f8334a8.

This candidate indexes the three published practical guides and the published citation guide using their exact SHA-256 pins. Existing editorial search and retrieval schemas and the 14 MCP tool names remain unchanged. Guide results add document kind/version and source links. Existing article records and historical datasets are not edited. The original search ranking and query/limit validation are reused.

The Mac test run passed 11/11 offline tests against the original editorial class and four exact published JSON files. This is not a full service acceptance test. The original public guest functions, MCP service, and registry have not been changed.

Files are in registry/mcp/knowledge-v1. Use verify_reference_docs.py with --base-file pointing to the exact original knowledge_tools.py from the base commit, --guide-root pointing to the directory containing the three rendered guide JSON files, and --citation-root pointing to the directory containing guide.json. This verifier makes no network requests.

Expected original SHA-256: d21c647dc2377935e0e4b5dcf98ab84daef9d4248e1fcf68d28a9fbb0ea66a28.

Deployment requirements: verify the installed module and public document pins, obtain the existing deployment lock, preserve the current module and service configuration, stage both modules together, run the original and new component tests with the service interpreter, restart only the existing MCP service, check the exact fourteen read-only tools with the official SDK, verify the four new search/retrieval results and all original tests, and restore the original files if acceptance fails. Do not update the public registry or claim live availability until acceptance passes.
