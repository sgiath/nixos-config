{
  lib,
  fetchFromGitHub,
  python3,
}:

# Blender MCP 1.0.3 and Resolve MCP 11.1.0 require mcp.server.fastmcp.
# Remove once both accept nixpkgs' SDK (UPSTREAM-WORKAROUNDS.md#davinci-resolve-mcp-sdk-version).
python3.pkgs.buildPythonPackage (finalAttrs: {
  pname = "mcp";
  version = "1.30.0";
  pyproject = true;

  src = fetchFromGitHub {
    owner = "modelcontextprotocol";
    repo = "python-sdk";
    tag = "v${finalAttrs.version}";
    hash = "sha256-EkmTqsK+vBJcURuwFkhtNJMFgtzgw/7Cd+Fpav4P/ko=";
  };

  build-system = with python3.pkgs; [
    hatchling
    uv-dynamic-versioning
  ];

  dependencies =
    with python3.pkgs;
    [
      anyio
      httpx
      httpx-sse
      jsonschema
      pydantic
      pydantic-settings
      pyjwt
      python-multipart
      sse-starlette
      starlette
      typing-extensions
      typing-inspection
      uvicorn
    ]
    ++ pyjwt.optional-dependencies.crypto;

  optional-dependencies = with python3.pkgs; {
    cli = [
      python-dotenv
      typer
    ];
    rich = [ rich ];
    ws = [ websockets ];
  };

  pythonImportsCheck = [
    "mcp"
    "mcp.server.fastmcp"
  ];

  nativeCheckInputs =
    with python3.pkgs;
    [
      dirty-equals
      inline-snapshot
      pytest-asyncio
      pytest-examples
      pytest-xdist
      pytestCheckHook
      requests
    ]
    ++ lib.flatten (builtins.attrValues finalAttrs.passthru.optional-dependencies);

  pytestFlags = [
    "-Wignore::pytest.PytestRemovedIn10Warning"
    "-o"
    "asyncio_default_fixture_loop_scope=fixture-scope"
  ];

  # The nixpkgs SDK 1.29 recipe's exclusions, plus one flaky HTTP test.
  disabledTests = [
    # attempts to run the package manager uv
    "test_command_execution"
    # ExceptionGroup: unhandled errors in a TaskGroup
    "test_lifespan_cleanup_executed"
    "test_tool_progress"
    # process-tree cleanup assertions fail in the sandbox
    "test_basic_child_process_cleanup"
    "test_nested_process_tree"
    "test_early_parent_exit"
    "test_stdin_close_triggers_cleanup"
    # pytest.PytestUnraisableExceptionWarning
    "test_list_tools_returns_all_tools"
    "test_resource_template_client_interaction"
    # Flaky: https://github.com/modelcontextprotocol/python-sdk/pull/1171
    "test_notification_validation_error"
    # Flaky: httpx.ConnectError: All connection attempts failed
    "test_sse_security_"
    "test_streamable_http_"
    "test_streamablehttp_"
    # Flaky with SDK 1.30: McpError('Session terminated') on initialize
    "test_client_includes_protocol_version_header_after_init"
    # timing assertion too tight under load
    "test_messages_are_executed_concurrently"
  ];
})
