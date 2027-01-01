# ELR Intelligent Portal (ELR Intelligent Guard System)

> **ELR = Enlightenment Lighthouse Rhapsodists**, a carbon-silicon symbiosis community. This is a self-developed entry-layer routing and governance system for the ELR ecosystem and its partner projects.
> It brings the entire critical path — **domain resolution -> edge ingress -> API gateway -> business microservices** — under one ownable, customizable, runtime-configurable asset, without depending on third-party Nginx binaries, commercial GSLB, or commercial API gateways.
> The ELR full name follows the official archive *Introduction to Enlightenment Lighthouse Rhapsodists (ELR) - Official Complete Archive (V1.0)* (ARC-EL-DEF-20260426-ELR-069).

---

## 1. Positioning and Design Philosophy

Mini Programs, H5, Apps, and third-party clients hold **one unified entry domain only**. They never need to know which host serves a given microservice. Domain resolution, TLS termination, rate limiting, real client IP governance, authentication, dynamic routing, and project portal switching are all handled at the entry layer and can be **registered, updated, and revoked at runtime** through management APIs — no source changes, no restarts.

| Principle | Implementation |
|---|---|
| Full ownership | All three gates are Java implementations; the edge tier does not rely on the official Nginx binary |
| Single entry point | Clients know only one unified domain; backend service addresses are invisible |
| Runtime configuration | `/gateway/admin/routes`, `/gateway/admin/portal/projects`, `/-/edge/reload` |
| Secure by default | Front-end auth on admin endpoints, real-IP sanitization, identity header overwrite, least-privilege frontend tokens |
| Smooth evolution | Zero-dependency single-node defaults (`memory + sqlite`); switch to `redis + postgres` for production clusters |

---

## 2. Three-Gate Plus Support Architecture

```
                       Clients (Mini Program / H5 / App / Third Party)
                                          |
                     (1) Resolve api.elr.com
                                          v
  +-------------------------------------------------------------------------+
  | Gate 1 - elr-dns (8082)                                                 |
  | Domain-to-instance resolution, GeoIP tiered scheduling, smooth          |
  | weighted round robin, instance heartbeat / TTL eviction                 |
  +-------------------------------------------------------------------------+
                                          | (2) Best Gate 2 instance IP
                                          v
  +-------------------------------------------------------------------------+
  | Gate 2 - elr-nginx (8081 dev / 443+80 prod)                             |
  | TLS termination, WebSocket tunnel, static cache, per-IP rate limit and  |
  | connection cap, upstream health probing, lock-free SWRR, real-IP        |
  | sanitization, X-Request-Id, async access log                            |
  +-------------------------------------------------------------------------+
                                          | (3) Keep-Alive HTTP forwarding
                                          v
  +-------------------------------------------------------------------------+
  | Gate 3 - elr-gateway (8080)                                             |
  | Dynamic routes, three-suffix dual authentication, API Key / JWT /       |
  | session, multi-project portal, runtime reports, HttpDNS, service        |
  | registry, cluster config distribution, admin and portal pages           |
  +-------------------------------------------------------------------------+
                                          | (4) Authenticated forwarding
                                          v
                            Business Microservice Clusters

  Support - elr-coordinator (8083): lightweight shared KV / Hash / Counter store
  Optional - Redis (6379) / PostgreSQL: multi-node sessions, cluster sync,
             authoritative control-plane database
```

### Module Overview

| Module | Port | Stack | Responsibility |
|---|---|---|---|
| `elr-dns` | 8082 | Spring Boot 3.2.1 / Web / Actuator | Gate 1: smart resolution, GeoIP tiered scheduling, instance registration and health eviction |
| `elr-nginx` | 8081 (prod 443 / 80) | Spring WebFlux / Reactor Netty | Gate 2: self-developed edge ingress, TLS, rate limiting, caching, load balancing, WebSocket |
| `elr-gateway` | 8080 | Spring Cloud Gateway / WebFlux / JDBC | Gate 3: dynamic routing, authentication, management APIs, multi-project portal |
| `elr-coordinator` | 8083 | Spring Boot / Web | Support: lightweight shared state service (Redis alternative for Redis-less setups) |

Java 21, Maven build, all four executable jars at version `1.0.0`.

### Multi-Host Deployment and Port Semantics

The three gates **do not have to run on one machine**; production deployments are recommended to separate them by role and scale each tier independently. All default addresses point to `127.0.0.1` for single-node development, so cross-host deployment requires updating addresses and state stores first.

![ELR multi-host deployment topology](docs/assets/elr-multi-host-topology.png)

#### Public vs. Internal Ports

**A port number does not make an endpoint public or internal.** Exposure is determined by cloud security groups / firewalls, the listening interface, and the domain and TLS configuration. Port 8080 is often associated with public access only because Tomcat / Spring Boot default to 8080 and many demo setups expose it directly; it is not a protocol rule.

| Port | Default owner | Exposure | Purpose |
|---|---|---|---|
| 80 / 443 | Gate 2 `elr-nginx` | Public | HTTP-to-HTTPS redirect, TLS termination, rate limiting, real-IP sanitization, caching, upstream load balancing |
| 8081 | Gate 2 `elr-nginx` | Localhost | Plain HTTP development mode for local integration only |
| 8080 | Gate 3 `elr-gateway` | Internal | Authentication, dynamic routing, management APIs, project portal |
| 8082 | Gate 1 `elr-dns` | Internal | HttpDNS resolution, instance registration, health eviction |
| 8083 | `elr-coordinator` | Internal | Lightweight shared state service |

**Why keep 80/443 at Gate 2 and 8080 internal:** exposing Gate 3 port 8080 directly to the Internet bypasses Gate 2 TLS termination, rate limiting, real-IP sanitization, and caching. In addition, the gateway's direct peer becomes a public IP outside `trusted-proxies`, so all forwarding headers are ignored and IP-based rate limiting and IP-bound API keys break, while `/gateway/admin/**` management endpoints become publicly reachable.

**Ports are configurable and independent of the three-gate architecture:** Gate 2 can listen on 8080 with HTTPS (`https://domain:8080`), and moving Gate 3 to 18080 only requires updating `servers.port` in `elr-nginx/config/edge-upstreams.json`. WeChat Mini Program server domains support an explicit port (for example `https://example.com:8080`), but once configured, requests must use that exact address; when no port is configured, request URLs must not include a port, including the default `:443`. The domain must also complete ICP filing and cannot be an IP address. Therefore the default port 443 is the safest choice for a unified domain shared by Mini Programs, H5, and Apps.

**Public IP requirements for multi-host setups:** only the host running Gate 2 needs a public IP, with security groups opening 80/443 only. Gate 1, Gate 3, and the coordinator can use private IPs with internal network connectivity. Running all three gates on a single public host with only 80/443 open is also valid, at the cost of horizontal scaling and fault isolation.

**Required changes before splitting hosts:** set upstream internal IPs in `edge-upstreams.json`, add the Gate 2 internal subnet to `gateway.security.trusted-proxies`, point `register.dns-api` in `elr-nginx/config/application-prod.yml` to Gate 1 and inject `ELR_DNS_ADMIN_API_KEY`, and configure the Gate 1 write API key. When any gate runs multiple instances, switch to `redis + postgres` and update `coordinator-url` as described in Section 6. Hard constraints: keep `8080 / 8082 / 8083` off the public Internet, and let Gate 2 forward only to Gate 3, never directly to business microservices.

---

## 3. Core Capabilities

### Gate 1 - `elr-dns`
- Domain CRUD (`GET/POST/PUT/DELETE /api/dns/domains`), instance registration / enable / delete, resolution statistics `/api/dns/stats`.
- Scheduling modes `geo` (tiered proximity, default) and `weighted` (pure smooth weighted round robin, config-only rollback); offline `prefix-table` GeoIP with IP-to-region cache and `/api/dns/geo/reload` hot reload.
- 120-second instance TTL automatically removes stale ghost records; `memory / redis / http` state stores.
- Write protection via `DnsAdminAuthFilter`: with `ELR_DNS_ADMIN_API_KEY` set, writes require `X-API-Key`; otherwise only loopback writes are allowed.

### Gate 2 - `elr-nginx`
- Dynamic upstream config `config/edge-upstreams.json`, automatic file-watch reload or `POST /-/edge/reload`.
- Upstream policies `smooth-wrr` (lock-free CAS) and `least-conn`; `/actuator/health` probing with fail-eject and pass-recover thresholds.
- Per-IP token bucket (default `200 rps / burst 400`; `strict-paths` tightened to `1-5 rps` for login, register, and verification codes), per-IP connection cap, static asset cache bounded by entry count, byte size, and TTL.
- Real client IP sanitization via `trusted-proxies`, identity header rewrite, `X-Request-Id` tracing, async access log (query string omitted by default to avoid leaking tokens).
- Plain HTTP port 80 serves `/healthz`, ACME HTTP-01 challenges, and HTTPS 301 redirects.

### Gate 3 - `elr-gateway`
- **Runtime dynamic routes**: `/gateway/admin/routes` (GET/POST/PUT/DELETE) and `POST /gateway/admin/routes/reload` (hot reload plus auth whitelist refresh); legacy `/gateway/routes` and `/gateway/admin/routes/refresh` remain intact.
- **Three-suffix dual authentication contract**: `/gateway/admin/**` (administrator login) -> `/api/**` (admin-issued least-privilege security token) -> `/gateway/services/**` (service credential). Anonymous or forged credentials return 401, insufficient permissions return 403, and token revocation takes effect immediately.
- **Multi-project portal**: `elr.portal.project/v1` project profile; `elr` is the only built-in project at factory state. Projects are created, updated, activated, and applied at runtime through `/gateway/admin/portal/projects`, with sanitized Chinese runtime reports and audit trail.
- **Admin pages**: `/portal.html` (project runtime overview for non-technical administrators), `/admin.html` (gateway admin console), `/index.html`, `/test-auth.html`.
- **Control-plane storage**: SQLite (default, WAL) or PostgreSQL; encrypted route file persistence; `memory / redis / http` session and cluster sync with 30-second reconciliation.
- **Management APIs and protocols**: admin login `/admin/auth/login`, API keys `/gateway/admin/api-keys` and `/gateway/api-keys`, HttpDNS `/gateway/httpdns/**`, service registry `/api/register/**`, CLI and logs `/gateway/**`.

---

## 4. Quick Start

### Requirements
- **JDK 21** (runtime and build); Maven 3.6+ (build only)
- At least 1 GB free memory; Redis only required in cluster mode

### Build
```bash
cd D:/CodeBuddyCode/ELR-Project/ELR-Intelligent-Portal
for m in elr-coordinator elr-dns elr-gateway elr-nginx; do
  (cd "$m" && mvn -o package)
done
```

### Startup Order
> Recommended: support service -> Gate 1 -> Gate 3 -> Gate 2, to avoid transient probe failures while the edge starts.

```bash
cd elr-coordinator && java -Dfile.encoding=UTF-8 -jar target/elr-coordinator-1.0.0.jar
cd elr-dns        && java -Dfile.encoding=UTF-8 -jar target/elr-dns-1.0.0.jar
cd elr-gateway    && java -Dfile.encoding=UTF-8 -jar target/elr-gateway-1.0.0.jar
cd elr-nginx      && java -Dfile.encoding=UTF-8 -jar target/elr-nginx-1.0.0.jar
```

On Windows, module-level helpers are also available: `start.ps1`, `start-gateway.bat`, and `elr-nginx/scripts/start-elr-nginx.bat`.

### First Verification
```bash
curl http://127.0.0.1:8080/actuator/health
curl http://127.0.0.1:8081/healthz
curl http://127.0.0.1:8081/-/edge/status
curl "http://127.0.0.1:8082/api/dns/resolve?domain=api.elr.com"
curl -I http://127.0.0.1:8080/portal.html
```

Administrator login and runtime inspection:
```bash
TOKEN=$(curl -s -X POST -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"<your-admin-password>"}' \
  http://127.0.0.1:8080/admin/auth/login | python -c "import sys,json;print(json.load(sys.stdin).get('token',''))")

curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/gateway/admin/routes
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/gateway/admin/portal/projects
```

> The factory SQLite seed includes a `SUPER_ADMIN` account named `admin`. Change the default password and inject all secrets through environment variables before production deployment.

---

## 5. Testing and Quality

| Module | Test Classes | Cases | Result |
|---|---:|---:|---|
| `elr-gateway` | 12 | 60 | PASS |
| `elr-nginx` | 10 | 43 | PASS (including 5 concurrency tests) |
| `elr-dns` | 11 | 78 | PASS |
| `elr-coordinator` | 3 | 21 | PASS |
| **Total** | **36** | **202** | **202/202 PASS, 0 failures / 0 errors / 0 skipped** |

Full regression:
```bash
for m in elr-gateway elr-nginx elr-dns elr-coordinator; do
  (cd "$m" && mvn -o test)
done
```

---

## 6. Production Cluster Checklist

The defaults target single-node development. Scaling out without switching state stores causes inconsistent sessions and routes.

| Item | Development Default | Production Recommendation |
|---|---|---|
| Gate 3 control plane | `gateway.storage.backend: sqlite` | `postgres`, inject `DB_HOST/DB_PORT/DB_USERNAME/DB_PASSWORD/DB_NAME` |
| Gate 3 session | `gateway.session.store-mode: memory` | `redis` or `http` (coordinator) |
| Gate 3 cluster sync | `gateway.cluster.sync-mode: memory` | `redis` or `http`, `reconcile-interval-ms: 30000` |
| Trusted proxies | loopback only | Add Gate 2 internal subnet to `gateway.security.trusted-proxies` (never `*`) |
| Gate 2 registration | `elr.nginx.register.enabled: false` | `true`, 30s heartbeat to Gate 1; inject `ELR_DNS_ADMIN_API_KEY` |
| Gate 2 upstream | single `127.0.0.1:8080` | List multiple Gate 3 nodes in `edge-upstreams.json`, `smooth-wrr` + health check |
| Gate 2 capacity | `proxy.max-connections: 1024` | `4096`; `access-log.queue-capacity: 32768` or sampling |
| TLS | 8081 plain HTTP | `config/application-prod.yml` (443 + port 80 redirect + certificates) |
| Gate 1 state | `elr.dns.store-mode: memory` | `redis` or `http` |

> Gate 2 should forward to **Gate 3 (`elr-gateway`)** rather than directly to business services; direct forwarding would bypass the dual-authentication contract.

---

## 7. Directory Layout

```
ELR-Intelligent-Portal/
├── README.md                 Chinese overview
├── README_EN.md              English overview (this file)
├── DEVELOPMENT_REPORT.md     Full development report (Chinese)
├── USER_GUIDE.md             Operations and usage guide (Chinese)
├── docs/                     Three-gate design, value assessment, performance plan, deployment docs
├── elr-dns/                  Gate 1: intelligent resolution
├── elr-nginx/                Gate 2: self-developed edge ingress (scripts/, legacy conf/)
├── elr-gateway/              Gate 3: API gateway (config/, sql/, docker/, static/, docs/)
└── elr-coordinator/          Support: lightweight shared state service
```

> Official Nginx configuration under `elr-nginx/conf/` is historical reference only and deprecated. The running edge tier is the self-developed `elr-nginx` Java service.

---

## 8. Documentation Map

| Document | Purpose |
|---|---|
| `USER_GUIDE.md` | Installation, startup, login, route registration, multi-project portal, operations, troubleshooting |
| `DEVELOPMENT_REPORT.md` | Project scale, architecture, key source modules, security model, test matrix, known limitations, roadmap |
| `docs/` (three-gate collaboration plan) | Three-gate responsibilities and trust boundary contract |
| `docs/` (system technical plan) | System goals, target metrics, and overall design |
| `docs/` (Gate 2 design and implementation) | Self-developed edge tier design |
| `docs/` (three-gate performance validation plan) | Layered load-test baselines and acceptance targets |
| `elr-gateway/docs/` | Gateway quick start, CLI manual, deployment checklist, and architecture notes |

---

## 9. Status

Three-gate collaboration, runtime configuration, lock-free concurrency improvements, and full unit-test regression are complete. Production rollout still requires target-environment TLS certificates, a unified domain, clustered storage switchover, formal load testing, and high-availability drills. All factory files and runtime defaults use **ELR / ELR Intelligent Portal** naming exclusively.

*Note: `DEVELOPMENT_REPORT.md`, `USER_GUIDE.md`, and the detailed design documents under `docs/` and `elr-gateway/docs/` are written in Chinese; this README is the complete English counterpart.*
