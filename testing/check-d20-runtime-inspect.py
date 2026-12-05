#!/usr/bin/env python3
"""Keep the batched D20 inspection valid for healthless one-shot containers."""

from pathlib import Path
import subprocess


verifier_path = Path(__file__).resolve().parent.parent / "tools/verify-d20-runtime.sh"
syntax = subprocess.run(
    ["bash", "-n", str(verifier_path)], capture_output=True, text=True
)
if syntax.returncode:
    raise SystemExit(
        "D20 runtime verifier is not valid Bash:\n" + syntax.stderr.strip()
    )
verifier = verifier_path.read_text()
# Compose-shape assertions moved to a checker that runs before convergence, so
# they are required there rather than in the runtime verifier. The protection is
# unchanged: each fact must still be asserted by exactly one owner.
shape_path = Path(__file__).resolve().parent.parent / "tools/check-compose-shape.py"
shape = shape_path.read_text() if shape_path.is_file() else ""
oauth_web_context = (
    Path(__file__).resolve().parent.parent
    / "platform/openmrs-module-oauth2login/omod/src/main/resources/webModuleApplicationContext.xml"
).read_text()
oauth_dispatcher = (
    Path(__file__).resolve().parent.parent
    / "platform/openmrs-module-oauth2login/omod/src/main/java"
    / "org/openmrs/module/oauth2login/web/CustomDispatcherServlet.java"
).read_text()
oauth_bean_factory = (
    Path(__file__).resolve().parent.parent
    / "platform/openmrs-module-oauth2login/omod/src/main/java"
    / "org/openmrs/module/oauth2login/web/controller/OAuth2BeanFactory.java"
).read_text()
oauth_exception_resolver = (
    Path(__file__).resolve().parent.parent
    / "platform/openmrs-module-oauth2login/omod/src/main/java"
    / "org/openmrs/module/oauth2login/web/Oauth2ExceptionResolver.java"
).read_text()
oauth_bean_factory_compact = "".join(oauth_bean_factory.split())
failures = []
safe_health = '{{with index .State "Health"}}{{index . "Status"}}{{else}}none{{end}}'
unsafe_health = "{{if .State.Health}}"

if safe_health not in verifier:
    raise SystemExit("D20 inspect does not safely read the optional Health map")
if unsafe_health in verifier:
    raise SystemExit("D20 inspect directly dereferences the optional Health key")
if verifier.count("2>/dev/null || true)") != 2:
    raise SystemExit("D20 expected edge rejections must suppress only their curl diagnostics")
if "--retry-connrefused --retry-max-time 150" not in verifier:
    raise SystemExit(
        "D20 route readiness does not tolerate the bounded coherent-backup quiesce window"
    )
if "run_d20_check()" not in verifier:
    raise SystemExit("D20 runtime verifier has no collect-all section owner")
if "D20_COLLECTIVE=FAIL" not in verifier or "D20_COLLECTIVE=PASS" not in verifier:
    raise SystemExit("D20 runtime verifier does not emit one collective verdict")
if "D20_CHECK=BLOCKED" not in verifier:
    raise SystemExit("D20 runtime verifier does not preserve blocked dependencies")
if 'if [ "$restarts" != 0 ]' in verifier:
    raise SystemExit("D20 current-state gate still rejects historical restart counts")
if '[ "$after" = "$before" ]' not in verifier:
    raise SystemExit("D20 no longer rejects restart-count changes during its stability window")

orthanc_runtime_readbacks = (
    '/usr/share/orthanc/provenance/active-plugin-sha256.txt',
    'sha256sum --check "$manifest"',
)
for readback in orthanc_runtime_readbacks:
    if readback not in verifier:
        raise SystemExit(f"D20 runtime omits Orthanc activation readback: {readback}")

orthanc_shape_assertions = (
    "orthanc-healthcheck",
    "orthanc-eip-ordering",
    "ohif-publication",
    "ohif-data-source",
    "orthanc-public-port",
    "orthanc-auth-ordering",
)
for assertion in orthanc_shape_assertions:
    if assertion not in shape:
        raise SystemExit(f"compose-shape checker omits Orthanc wiring assertion: {assertion}")

if 'f"{scheme}://{pacs_host}/ohif/"' not in shape and 'f"https://{pacs_host}/ohif/"' not in shape:
    failures.append("compose-shape checker does not derive the canonical PACS OHIF root")
if r'expected="$(awk "{print \$2}" "$manifest" | LC_ALL=C sort)"' not in verifier:
    failures.append("D20 Orthanc plugin verifier does not read the manifest filename field")
if r'expected="$(awk "{print \\$2}" "$manifest" | LC_ALL=C sort)"' in verifier:
    failures.append("D20 Orthanc plugin verifier expands an unset shell positional parameter")

oauth_configuration_exclusion = (
    '<context:exclude-filter type="annotation" '
    'expression="org.springframework.context.annotation.Configuration" />'
)
if oauth_configuration_exclusion in oauth_web_context:
    failures.append(
        "OAuth custom servlet excludes the request-scoped client context required by its child security filter"
    )

oauth_dispatcher_requirements = {
    'servletReg.setLoadOnStartup(1);':
        "OAuth custom servlet is not initialized before its child context is addressed",
    'if (servletReg == null)':
        "OAuth custom servlet registration collision is not rejected explicitly",
    'if (!mappingConflicts.isEmpty())':
        "OAuth custom servlet mapping conflict is not rejected explicitly",
    'new DelegatingFilterProxy("springSecurityFilterChain")':
        "OAuth security proxy does not name the child security-chain target",
    'securityFilter.setContextAttribute(FrameworkServlet.SERVLET_CONTEXT_PREFIX + servletName);':
        "OAuth security proxy does not address the custom servlet child context",
    'servletContext.addFilter("oauth2loginSpringSecurityFilterChain", securityFilter)':
        "OAuth security proxy retains a root-chain registration-name collision",
    'true, "/oauth2login", "/oauth2logout")':
        "OAuth child security chain is not bounded to its existing login/logout routes",
    'throw new IllegalStateException("Could not register the OAuth2 login servlet and security filter", ex);':
        "OAuth servlet/filter registration errors do not fail closed",
}
for source, failure in oauth_dispatcher_requirements.items():
    if source not in oauth_dispatcher:
        failures.append(failure)

oauth_dispatcher_forbidden = {
    "new org.springframework.web.filter.DelegatingFilterProxy()":
        "OAuth security proxy still resolves the root context implicitly",
    'true, "/*")':
        "OAuth child security chain still wraps every OpenMRS route",
    "log.error(ex.getStackTrace())":
        "OAuth servlet/filter registration errors are still swallowed",
}
for source, failure in oauth_dispatcher_forbidden.items():
    if source in oauth_dispatcher:
        failures.append(failure)

oauth_bean_factory_requirements = {
    '@Bean(name = "oauth2ClientContextFilter")':
        "OAuth child context does not explicitly own its redirect filter",
    '@Bean(name = "accessTokenRequest")':
        "OAuth child context does not explicitly own the request token state",
    '@Scope(value = "request", proxyMode = ScopedProxyMode.INTERFACES)':
        "OAuth access-token request is not an interface-proxied request-scoped bean",
    '@Bean(name = "oauth2ClientContext")':
        "OAuth child context does not explicitly own the session client context",
    '@Scope(value = "session", proxyMode = ScopedProxyMode.INTERFACES)':
        "OAuth client context is not an interface-proxied session-scoped bean",
    'new DefaultOAuth2ClientContext(accessTokenRequest)':
        "OAuth session context is not constructed with the current request proxy",
}
for source, failure in oauth_bean_factory_requirements.items():
    if source not in oauth_bean_factory:
        failures.append(failure)

if ('getOAuth2ClientContext(@Qualifier("accessTokenRequest")'
        'AccessTokenRequestaccessTokenRequest)') not in oauth_bean_factory_compact:
    failures.append("OAuth session context does not receive the request proxy through bean-method injection")

if "EnableOAuth2Client" in oauth_bean_factory:
    failures.append("OAuth child context still depends on incompatible field-injected EnableOAuth2Client beans")

oauth_exception_requirements = {
    "ex instanceof AccessTokenRequiredException":
        "OAuth missing-request state is not handled at its existing exception owner",
    "response.setStatus(HttpServletResponse.SC_INTERNAL_SERVER_ERROR);":
        "OAuth missing-request state does not fail closed with an internal error",
    "return new ModelAndView();":
        "OAuth missing-request state is still eligible for confidential exception serialization",
}
for source, failure in oauth_exception_requirements.items():
    if source not in oauth_exception_resolver:
        failures.append(failure)

if failures:
    raise SystemExit("\n".join(failures))

print("D20_RUNTIME_INSPECT=PASS")
