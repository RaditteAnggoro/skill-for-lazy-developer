"""list_entry_points.py: detection per framework, precision, prefixes, filters, and discovery."""

import io
import json
from contextlib import redirect_stderr, redirect_stdout
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.evaluate_project_search import ROOT, load

tool = load("list_entry_points", ROOT / ".agents/skills/use-case-map/scripts/list_entry_points.py")

SPRING = '''package demo;
import org.springframework.web.bind.annotation.*;

// @GetMapping("/commented")
/* @PostMapping("/blocked") */
@RestController
@RequestMapping("/orders")
public class OrderController {
    @GetMapping("/{id}")
    public ResponseEntity<Map<String, Order>> find(@PathVariable("id") long id) { return cache.get("/x"); }

    @PostMapping
    @Transactional
    public Order create(@RequestBody Order order) { return order; }

    @RequestMapping(value = {"/a", "/b"}, method = {RequestMethod.PUT, RequestMethod.PATCH})
    public void change() { String text = "@GetMapping(\\"/string\\")"; }

    @DeleteMapping(path = Paths.ONE)
    public void remove() { }
}

@FeignClient("billing")
interface BillingClient {
    @GetMapping("/invoices")
    List<Invoice> invoices();
}
'''


def found(name, text):
    """(kind, method, route, handler, line) for each entry in one file."""
    return [(e["kind"], e["method"], e["route"], e["handler"], e["line"]) for e in tool.extract(name, text)]


def named(name, text):
    return [(e["kind"], e["framework"], e["handler"], e.get("name"), e["line"]) for e in tool.extract(name, text)]


class HttpTests(unittest.TestCase):
    maxDiff = None

    def test_spring_prefix_arrays_methods_and_outbound_clients(self):
        self.assertEqual(found("OrderController.java", SPRING), [
            ("http", "GET", "/orders/{id}", "find", 9), ("http", "POST", "/orders", "create", 12),
            ("http", "PUT|PATCH", "/orders/a", "change", 16), ("http", "PUT|PATCH", "/orders/b", "change", 16),
            ("http", "DELETE", None, "remove", 19)])
        entries = tool.extract("OrderController.java", SPRING)
        self.assertEqual((entries[0]["prefix"], entries[0]["route_joined"]), ("/orders", True))
        self.assertNotIn("route_joined", entries[-1])  # the literal is unknown, so nothing is joined

    def test_spring_without_prefix_keeps_the_literal(self):
        text = 'class A {\n  @GetMapping("list")\n  fun all(): List<X> = x\n  @GetMapping\n  fun root() = 1\n}\n'
        self.assertEqual(found("A.kt", text), [("http", "GET", "list", "all", 2), ("http", "GET", "", "root", 4)])
        self.assertNotIn("prefix", tool.extract("A.kt", text)[0])

    def test_webflux_functional_routes(self):
        text = 'RouterFunction<R> routes(H h) {\n  return route(GET("/people"), h::list)\n    .POST("/people", h::add).build();\n}\n'
        self.assertEqual(found("R.java", text), [("http", "GET", "/people", None, 2), ("http", "POST", "/people", "h::add", 3)])

    def test_jax_rs(self):
        text = ('import jakarta.ws.rs.*;\n@Path("/books")\npublic class Books {\n  @GET\n  @Path("/{id}")\n  public Book one() { }\n'
                '  @Path("new")\n  @POST\n  public Book add() { }\n  @DELETE\n  public void clear() { }\n}\n')
        self.assertEqual(found("Books.java", text), [("http", "GET", "/books/{id}", "one", 4), ("http", "POST", "/books/new", "add", 8),
                                                     ("http", "DELETE", "/books", "clear", 10)])
        retrofit = 'import retrofit2.http.GET;\ninterface Api { @GET("/users") Call<X> users(); }\n'
        self.assertEqual(found("Api.java", retrofit), [])

    def test_fastapi_and_flask(self):
        text = ('from fastapi import APIRouter\nrouter = APIRouter(prefix="/users")\n\n@router.get("/{id}")\n@audit(level=1)\n'
                'async def show(id): ...\n\n@router.post("")\ndef add(): ...\n\n# @router.get("/old")\n@app.delete("/x")\ndef gone(): ...\n')
        self.assertEqual(found("api.py", text), [("http", "GET", "/users/{id}", "show", 4), ("http", "POST", "/users", "add", 8),
                                                 ("http", "DELETE", "/x", "gone", 12)])
        text = ('"""\n@app.route("/doc")\n"""\nfrom flask import Blueprint\nblueprint = Blueprint("b", __name__, url_prefix="/admin")\n'
                '@blueprint.route("/x", methods=["GET", "POST"])\ndef x(): ...\n@app.route("/y")\ndef y(): ...\n')
        self.assertEqual(found("web.py", text), [("http", "GET|POST", "/admin/x", "x", 6), ("http", "GET", "/y", "y", 8)])
        self.assertEqual({e["framework"] for e in tool.extract("web.py", text)}, {"flask"})

    def test_django_and_rest_framework(self):
        text = ('from django.urls import include, path, re_path\nurlpatterns = [\n    path("", views.home),\n'
                '    path("orders/<int:id>/", views.OrderView.as_view(), name="order"),\n    re_path(r"^old/$", old),\n'
                '    path("api/", include("api.urls")),\n]\n')
        self.assertEqual(found("shop/urls.py", text), [("http", None, "", "views.home", 3),
                                                       ("http", None, "orders/<int:id>/", "views.OrderView", 4), ("http", None, "^old/$", "old", 5)])
        text = ('from rest_framework.decorators import api_view\n@api_view(["GET", "POST"])\ndef items(request): ...\n'
                'router.register(r"users", UserViewSet)\nadmin.site.register(User, UserAdmin)\n')
        self.assertEqual(found("views.py", text), [("http", "GET|POST", None, "items", 2), ("http", None, "users", "UserViewSet", 4)])
        self.assertEqual(found("other.py", 'path("x", y)\n'), [])

    def test_node_call_styles(self):
        text = ("const express = require('express');\nconst app = express();\nconst orders = express.Router();\n"
                "app.get('/x', auth, controller.list);\n// app.get('/commented', h);\norders.post(\n  '/y', (req, res) => {});\n"
                "app.route('/z').get(show).put(save);\napp.all('/w', h); app.get('/v', h);\napp.get('env');\napp.get('title', h);\n")
        self.assertEqual(found("server.js", text), [
            ("http", "GET", "/x", "controller.list", 4), ("http", "POST", "/y", None, 6), ("http", "GET", "/z", "show", 8),
            ("http", "PUT", "/z", "save", 8), ("http", None, "/w", "h", 9), ("http", "GET", "/v", "h", 9)])
        text = ("import Router from '@koa/router';\nconst router = new Router({ prefix: '/k' });\n"
                "router\n  .get('/a', list)\n  .del('/b', drop);\n")
        self.assertEqual(found("k.ts", text), [("http", "GET", "/k/a", "list", 4), ("http", "DELETE", "/k/b", "drop", 5)])
        self.assertEqual(tool.extract("k.ts", text)[0]["framework"], "koa")
        text = ("import Fastify from 'fastify';\nfastify.get<{ Params: P }>('/f', { schema }, handler);\n"
                "fastify.route({ method: 'PUT', url: '/g', handler: save });\n")
        self.assertEqual(found("f.ts", text), [("http", "GET", "/f", "handler", 2), ("http", "PUT", "/g", "save", 3)])
        self.assertEqual(tool.extract("f.ts", text)[0]["framework"], "fastify")

    def test_nestjs(self):
        text = ("import { Controller, Get, Post } from '@nestjs/common';\n@Controller('cats')\nexport class Cats {\n  @Get()\n"
                "  all() {}\n  @Post(':id')\n  @UseGuards(A)\n  async add(@Body() dto: Dto): Promise<X> {}\n  @Cron('0 0 * * *')\n  nightly() {}\n"
                "  @EventPattern('order.made')\n  made() {}\n}\n@Controller({ path: 'dogs' })\nexport class Dogs {\n  @Get('a')\n  a() {}\n}\n")
        self.assertEqual(found("cats.controller.ts", text), [
            ("http", "GET", "/cats", "all", 4), ("http", "POST", "/cats/:id", "add", 6), ("job", None, None, "nightly", 9),
            ("listener", None, None, "made", 11), ("http", "GET", "/dogs/a", "a", 16)])

    def test_nextjs_file_routes(self):
        text = "export async function GET(req) {}\nexport const POST = handler;\nexport const dynamic = 'x';\n"
        self.assertEqual(found("src/app/(shop)/api/items/[id]/route.ts", text),
                         [("http", "GET", "/api/items/[id]", "GET", 1), ("http", "POST", "/api/items/[id]", "POST", 2)])
        self.assertEqual(found("app/api/auth/route.ts", "export { handler as GET, handler as POST }\n"),
                         [("http", "GET", "/api/auth", "GET", 1), ("http", "POST", "/api/auth", "POST", 1)])
        self.assertEqual(found("pages/api/users/index.ts", "export default async function users(req, res) {}\n"),
                         [("http", None, "/api/users", "users", 1)])
        self.assertEqual(found("pages/api/client.js", "export default { list() {} }\n"), [])
        self.assertEqual(found("lib/route.ts", text), [])

    def test_go(self):
        text = ('package main\nimport "github.com/gin-gonic/gin"\nfunc setup() {\n\tr := gin.Default()\n\tr.GET("/x", list)\n'
                '\tv1 := r.Group("/v1")\n\tusers := v1.Group("/users")\n\tusers.POST("", h.Create)\n}\n'
                'func other(users *gin.RouterGroup) {\n\tapp.GET("/y", func(c *gin.Context) {})\n\tclient.Get("/z", h)\n}\nfunc main() {\n}\n')
        self.assertEqual(found("main.go", text), [("http", "GET", "/x", "list", 5), ("http", "POST", "/v1/users", "h.Create", 8),
                                                  ("http", "GET", "/y", None, 11), ("command", None, None, "main", 14)])
        text = ('package web\nfunc Routes() {\n\thttp.HandleFunc("/a", a)\n\tmux.Handle("GET /b/{id}", b)\n'
                '\tr.HandleFunc("/c", c).Methods("POST")\n\tresp, _ := http.Get("/d", x)\n}\n')
        self.assertEqual(found("web.go", text), [("http", None, "/a", "a", 3), ("http", "GET", "/b/{id}", "b", 4), ("http", "POST", "/c", "c", 5)])
        for module, label in (("github.com/labstack/echo/v4", "echo"), ("github.com/go-chi/chi/v5", "chi")):
            text = 'package web\nimport "{}"\nfunc R() {{\n\te.GET("/x", h)\n\tr.Get("/y", h)\n}}\n'.format(module)
            self.assertEqual([e["framework"] for e in tool.extract("web.go", text)], [label, label])

    def test_laravel_and_rails(self):
        text = ("<?php\n# Route::get('/old', X::class);\nRoute::get('/x', [UserController::class, 'index']);\n"
                "Route::post('users', 'UserController@store');\nRoute::match(['get', 'post'], '/m', Both::class);\n"
                "Route::resource('photos', PhotoController::class);\nCache::get('/x', 1);\n")
        self.assertEqual(found("routes/web.php", text), [
            ("http", "GET", "/x", "UserController@index", 3), ("http", "POST", "users", "UserController@store", 4),
            ("http", "GET|POST", "/m", "Both", 5), ("http", None, "photos", "PhotoController", 6)])
        text = ("Rails.application.routes.draw do\n  root 'home#index'\n  get '/about', to: 'pages#about'\n  # get '/old', to: 'a#b'\n"
                "  match 'pay' => 'pay#run', via: [:get, :post]\n  resources :orders, only: [:index]\nend\n")
        self.assertEqual(found("config/routes.rb", text), [
            ("http", "GET", "/about", "pages#about", 3), ("http", "GET|POST", "pay", "pay#run", 5),
            ("http", "GET", "/", "home#index", 2), ("http", None, "orders", None, 6)])
        self.assertEqual(found("lib/client.rb", "get '/about', to: 'x#y'\n"), [])

    def test_aspnet(self):
        text = ('[ApiController]\n[Route("api/[controller]")]\npublic class OrdersController : ControllerBase\n{\n    [HttpGet("{id}")]\n'
                '    public async Task<ActionResult<Order>> Get(int id) => items[0];\n\n    [Authorize, HttpPost]\n    [Route("new")]\n'
                '    public IActionResult Create([FromBody] Order o) { return Ok(); }\n    [HttpDelete("/all")]\n    public void Clear() { }\n'
                '    // [HttpPut("x")]\n}\n')
        self.assertEqual(found("Orders.cs", text), [("http", "GET", "/api/[controller]/{id}", "Get", 5),
                                                    ("http", "POST", "/api/[controller]/new", "Create", 8), ("http", "DELETE", "/all", "Clear", 11)])
        text = 'var todos = app.MapGroup("/todos");\napp.MapGet("/x", () => 1);\ntodos.MapPost("/", Handlers.Add);\ncache.MapGet("/n", x);\n'
        self.assertEqual(found("Program.cs", text), [("http", "GET", "/x", None, 2), ("http", "POST", "/todos/", "Handlers.Add", 3)])

    def test_lookalikes_are_not_routes(self):
        for name, text in {
            "a.js": "map.get('/x'); map.get('/x', 1); cache.get(\"key\"); axios.get('/x', opts); request(app).get('/x', h);\n"
                    "api.get('/users');\napi.post('/users', payload);\nconst s = \"app.get('/x', h)\";\n",
            "a.py": 'map.get("/x")\ncache.get("key")\nrequests.get("/x")\nos.environ.get("X")\napp.get("/x")\n@mock.patch("a.b")\ndef f(): ...\n',
            "A.java": 'class A { void f() { map.get("/x"); cache.get("key"); } }\n',
            "a.go": 'package a\nfunc f() { cache.Get("/x", y); http.Get("/x"); m.Get("key", 1) }\n',
            "A.cs": 'class A { void F() { map.Get("/x"); var x = items["/x"]; } }\n',
            "a.php": "<?php $map->get('/x', 1); Cache::get('/x', 2);\n",
        }.items():
            with self.subTest(name):
                self.assertEqual(tool.extract(name, text), [])

    def test_comment_markers_inside_strings_and_expressions(self):
        text = "const u = 'http://x/*';\nconst q = /[\"'`/]/;\napp.get('/after', h);\nconst t = `a\n// ${x}\n`;\napp.get('/last', h);\n"
        self.assertEqual([e[2:] for e in found("a.js", text)], [("/after", "h", 3), ("/last", "h", 7)])


class BackgroundTests(unittest.TestCase):
    maxDiff = None

    def test_java_jobs_listeners_and_commands(self):
        text = ('import org.quartz.Job;\nimport org.springframework.batch.core.Job;\n@Scheduled(cron = "0 0 * * * *")\npublic void nightly() { }\n'
                '@KafkaListener(topics = {"a", "b"}, groupId = "g")\nvoid onOrder(String x) { }\n@RabbitListener(queues = "q")\nvoid onQ() { }\n'
                '@JmsListener(destination = "d")\nvoid onD() { }\n@SqsListener("s")\nvoid onS() { }\n@EventListener\nvoid onE(X e) { }\n'
                '@StreamListener("in")\nvoid onIn() { }\n@Bean\npublic Job importJob(X x) { }\n@Bean\nCommandLineRunner seed(Repo r) { }\n'
                'class Cleanup implements Job { }\n@Component class Boot implements Base, ApplicationRunner { }\n'
                'class Main { public static void main(String[] args) { } }\n')
        self.assertEqual(named("Jobs.java", text), [
            ("job", "spring", "nightly", None, 3), ("listener", "spring-kafka", "onOrder", "a", 5),
            ("listener", "spring-kafka", "onOrder", "b", 5), ("listener", "spring-rabbit", "onQ", "q", 7),
            ("listener", "spring-jms", "onD", "d", 9), ("listener", "spring-sqs", "onS", "s", 11), ("listener", "spring", "onE", None, 13),
            ("listener", "spring-cloud-stream", "onIn", "in", 15), ("job", "spring-batch", "importJob", None, 17),
            ("command", "spring", "seed", None, 19), ("job", "quartz", "Cleanup", None, 21), ("command", "spring", "Boot", None, 22),
            ("command", "java", "main", None, 23)])

    def test_python_jobs_listeners_and_commands(self):
        text = ("from celery import Celery, shared_task\n@shared_task\ndef a(): ...\n@app.task(bind=True)\ndef b(): ...\n"
                "@celery.task\ndef c(): ...\n")
        self.assertEqual(named("tasks.py", text), [("job", "celery", "a", None, 2), ("job", "celery", "b", None, 4), ("job", "celery", "c", None, 6)])
        self.assertEqual(named("k.py", "import faust\n@app.agent('orders')\nasync def on(s): ...\n"), [("listener", "faust", "on", "orders", 2)])
        self.assertEqual(named("d.py", "import dramatiq\n@dramatiq.actor\ndef act(): ...\n"), [("listener", "dramatiq", "act", None, 2)])
        self.assertEqual(named("p.py", "ch.basic_consume(queue='q', on_message_callback=cb)\n"), [("listener", "pika", "cb", "q", 1)])
        self.assertEqual(named("c.py", "from kafka import KafkaConsumer\nc = KafkaConsumer('t', group_id='g')\n"), [("listener", "kafka", None, "t", 2)])
        self.assertEqual(named("n.py", "@consumer('x')\ndef unclear(): ...\n"), [])
        text = "import click\n@click.command()\n@click.option('--x')\ndef run(x): ...\n\nif __name__ == \"__main__\":\n    sys.exit(run())\n"
        self.assertEqual(named("cli.py", text), [("command", "click", "run", None, 2), ("command", "python", "run", None, 6)])
        self.assertEqual(named("t.py", "import typer\n@app.command()\ndef go(): ...\n"), [("command", "typer", "go", None, 2)])
        self.assertEqual(named("shop/management/commands/sync.py", "class Command(BaseCommand):\n    pass\n"), [("command", "django", "Command", "sync", 1)])

    def test_node_jobs_and_listeners(self):
        text = ("import cron from 'node-cron';\nimport { Worker } from 'bullmq';\nimport { Kafka } from 'kafkajs';\n"
                "cron.schedule('0 0 * * *', nightly);\nnew Worker('mail', send);\nawait consumer.subscribe({ topics: ['a', 'b'] });\n"
                "await consumer.run({ eachMessage: async () => {} });\nstream$.subscribe(x => x);\n// cron.schedule('* * * * *', no);\n")
        self.assertEqual(named("w.ts", text), [
            ("job", "node-cron", "nightly", None, 4), ("job", "bullmq", "send", "mail", 5), ("listener", "kafkajs", None, "a", 6),
            ("listener", "kafkajs", None, "b", 6), ("listener", "kafkajs", None, None, 7)])
        self.assertEqual(named("q.js", "const Queue = require('bull');\nconst mail = new Queue('mail');\nmail.process(send);\ndata.process(x);\n"),
                         [("job", "bull", "send", None, 3)])
        self.assertEqual(named("web.js", "new Worker('./w.js', opts);\nstore.subscribe('x');\n"), [])

    def test_go_cron(self):
        text = 'package j\nimport "github.com/robfig/cron/v3"\nfunc J() {\n\tc.AddFunc("@daily", clean)\n}\n'
        self.assertEqual(named("j.go", text), [("job", "go-cron", "clean", None, 4)])

    def test_yaml(self):
        text = "name: Nightly\non:\n  schedule:\n    # - cron: '1 1 * * *'\n    - cron: '0 0 * * *'  # utc\n"
        self.assertEqual(named(".github/workflows/n.yml", text), [("job", "github-actions", None, "Nightly", 5)])
        text = "kind: Service\nmetadata:\n  name: web\n---\nkind: CronJob\nmetadata:\n  name: clean\nspec:\n  schedule: \"*/5 * * * *\"\n"
        self.assertEqual(named("k8s/cron.yaml", text), [("job", "kubernetes", None, "clean", 9)])
        self.assertEqual(named(".github/dependabot.yml", "updates:\n  - schedule:\n      interval: daily\n"), [])
        text = ("functions:\n  hello:\n    handler: src/h.main\n    events:\n      - schedule: rate(5 minutes)\ncustom:\n  other:\n    handler: no.no\n")
        self.assertEqual(named("serverless.yml", text), [("listener", "serverless", "src/h.main", "hello", 3), ("job", "serverless", None, None, 5)])
        text = ("Globals:\n  Function:\n    Handler: g.h\nResources:\n  Pay:\n    Type: AWS::Serverless::Function\n    Properties:\n"
                "      Handler: app.pay\n")
        self.assertEqual(named("template.yaml", text), [("listener", "aws-sam", "app.pay", "Pay", 8)])

    def test_manifests(self):
        text = '{\n  "name": "tool",\n  "bin": "cli.js",\n  "scripts": {\n    "build": "x \\"scripts\\": y",\n    "start": "node ."\n  },\n  "dependencies": {"a": "1"}\n}\n'
        self.assertEqual(named("package.json", text), [("command", "npm-bin", None, "tool", 3), ("command", "npm-script", None, "build", 5),
                                                       ("command", "npm-script", None, "start", 6)])
        self.assertEqual(named("package.json", '{"bin": {"a": "a.js"}}'), [("command", "npm-bin", None, "a", 1)])
        self.assertEqual(named("package.json", "{broken"), [])
        text = '[project]\nname = "x"\n[project.scripts]\n# old = "a:b"\nrun = "pkg.cli:main"\n[tool.x]\ny = "z"\n'
        self.assertEqual(named("pyproject.toml", text), [("command", "python-script", "pkg.cli:main", "run", 5)])


class LinkTests(unittest.TestCase):
    """Mounts, views, and scripts that need more than one file."""

    maxDiff = None

    def scan(self, files, **options):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve() / "project"
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        return tool.scan(root, **options)

    def routes(self, files, **options):
        """[(method, route, declared_route, route_joined)] and the notes."""
        report = self.scan(files, **options)
        return ([(e["method"], e["route"], e.get("declared_route"), e.get("route_joined")) for e in report["entries"] if e["kind"] == "http"],
                report.get("notes", []))

    ROUTER = "from fastapi import APIRouter\nrouter = APIRouter({})\n@router.get({})\ndef show(): ...\n"

    def test_fastapi_import_forms_and_own_prefix(self):
        files = {
            "src/app/routers/users.py": self.ROUTER.format('prefix="/users"', '"/{id}"'),
            "src/app/routers/tickets.py": self.ROUTER.format("", '"/tickets"'),
            "src/app/routers/audit.py": self.ROUTER.format("", '""'),
            "src/app/main.py": "from fastapi import FastAPI\nfrom app.routers import tickets\nfrom .routers.users import router\n"
                               "from app.routers.audit import router as audit_router\nAPI = '/api'\napp = FastAPI()\n"
                               "app.include_router(tickets.router, prefix='/api/v1')\napp.include_router(\n    router, prefix=f'{API}/v2')\n"
                               "app.include_router(audit_router, prefix='/audit')\n@app.get('/healthz')\ndef ok(): ...\n"}
        self.assertEqual(self.routes(files), ([
            ("GET", "/healthz", None, None), ("GET", "/audit", "", True), ("GET", "/api/v1/tickets", "/tickets", True),
            ("GET", "/api/v2/users/{id}", "/{id}", True)], []))

    def test_fastapi_chain_twice_mounted_and_package_reexport(self):
        files = {
            "app/routers/tickets.py": self.ROUTER.format("", '"/t"'),
            "app/routers/__init__.py": "from .tickets import router as tickets_router\n",
            "app/api.py": "from fastapi import APIRouter\nfrom app import routers\napi = APIRouter(prefix='/api')\n"
                          "api.include_router(routers.tickets_router, prefix='/v1')\napi.include_router(routers.tickets_router, prefix='/v2')\n",
            "app/main.py": "from .api import api\ndef setup(app):\n    app.include_router(api)\n"}
        self.assertEqual(self.routes(files), ([("GET", "/api/v1/t", "/t", True), ("GET", "/api/v2/t", "/t", True)], []))

    def test_fastapi_unresolved_mounts_keep_the_declared_route(self):
        router = self.ROUTER.format('prefix="/users"', '"/{id}"')
        main = "from fastapi import FastAPI\nfrom app.users import {}\napp = FastAPI()\napp.include_router({}, prefix={})\n"
        routes, notes = self.routes({"app/users.py": router, "app/main.py": main.format("router", "router", "settings.PREFIX")})
        self.assertEqual(routes, [("GET", "/{id}", "/{id}", False)])
        self.assertEqual(notes, ["app/main.py:4: mount of router not joined: its prefix is not a literal"])
        routes, notes = self.routes({"app/users.py": router, "app/main.py": main.format("build", "build()", "'/x'")})
        self.assertEqual(routes, [("GET", "/{id}", "/{id}", False)])
        self.assertIn("app/main.py:4: mount of a computed router not joined: the router could not be traced", notes)
        routes, notes = self.routes({"main.py": "app = FastAPI()\napp.include_router(vendor.router, prefix='/x')\n"})
        self.assertEqual((routes, notes), ([], ["main.py:2: mount of vendor.router not joined: the router could not be traced"]))
        routes, notes = self.routes({"app/users.py": self.ROUTER.format("", '"/a"')})  # never mounted
        self.assertEqual(routes, [("GET", "/a", "/a", False)])
        self.assertEqual(notes, ["app/users.py:2: no mount of router was traced; its routes are shown as declared"])

    def test_mount_cycle_ends(self):
        text = "a = APIRouter()\nb = APIRouter()\na.include_router(b, prefix='/b')\nb.include_router(a, prefix='/a')\n@a.get('/x')\ndef x(): ...\n"
        self.assertEqual(self.routes({"m.py": text})[0], [("GET", "/x", "/x", False)])

    def test_flask_registration_replaces_the_blueprint_prefix(self):
        files = {"shop/views.py": "from flask import Blueprint\nbp = Blueprint('a', __name__, url_prefix='/old')\n@bp.route('/x')\ndef x(): ...\n",
                 "shop/__init__.py": "from flask import Flask\ndef create_app():\n    app = Flask(__name__)\n    from .views import bp\n"
                                     "    app.register_blueprint(bp, url_prefix='/new')\n    return app\n"}
        self.assertEqual(self.routes(files), ([("GET", "/new/x", "/x", True)], []))

    NODE = "import { Router } from 'express';\nconst router = Router();\nrouter.get('/', list);\nrouter.put('/:id', save);\n"

    def test_express_import_forms(self):
        app = "import express from 'express';\n%s\nconst app = express();\napp.use(express.json());\napp.use('/api/patients', auth, %s);\n"
        joined = ([("GET", "/api/patients", "/", True), ("PUT", "/api/patients/:id", "/:id", True)], [])
        for statement, target, name, export in (
                ("import patientsRouter from './routes/patients';", "patientsRouter", "routes/patients.ts", "export default router;\n"),
                ("import patients from './routes/patients.js';", "patients", "routes/patients.ts", "export { router as default };\n"),
                ("import { router as patients } from './routes/patients';", "patients", "routes/patients.mjs", "export { router };\n"),
                ("import * as patients from './routes';", "patients.router", "routes/index.js", "export { router };\n"),
                ("const patients = require('./routes/patients');", "patients", "routes/patients.js", "module.exports = router;\n"),
                ("const { patients: p } = require('./routes/patients');", "p", "routes/patients.js", "module.exports = { patients: router };\n"),
                ("", "require('./routes/patients').router", "routes/patients.js", "exports.router = router;\n")):
            with self.subTest(statement or target):
                self.assertEqual(self.routes({"src/app.ts": app % (statement, target), "src/" + name: self.NODE + export}), joined)

    def test_express_nested_barrel_and_twice(self):
        files = {"src/users.js": "const router = require('express').Router();\nconst r = express.Router();\nr.get('/u', h);\nmodule.exports = r;\n",
                 "src/v1.js": "const express = require('express');\nconst v1 = express.Router();\nv1.use('/users', require('./users'));\nmodule.exports = { v1 };\n",
                 "src/app.js": "const express = require('express');\nconst { v1 } = require('./v1');\nconst BASE = '/api';\nconst api = express.Router();\n"
                               "const app = express();\napi.use('/v1', v1).use('/v2', v1);\napp.use(helmet());\napp.use(BASE, api);\napp.use(notFound);\n"}
        self.assertEqual(self.routes(files), ([("GET", "/api/v1/users/u", "/u", True), ("GET", "/api/v2/users/u", "/u", True)], []))
        files = {"a.ts": self.NODE + "export { router as a };\n", "index.ts": "export * from './a';\nexport { a as b } from './a';\n",
                 "main.ts": "import { b } from './index';\nconst app = express();\napp.use(b);\n"}
        self.assertEqual(self.routes(files)[0], [("GET", "/", "/", True), ("PUT", "/:id", "/:id", True)])

    def test_koa_router_mounts(self):
        files = {"posts.js": "const Router = require('@koa/router');\nconst posts = new Router({ prefix: '/posts' });\nposts.get('/:id', show);\nmodule.exports = posts;\n",
                 "app.js": "const Koa = require('koa');\nconst Router = require('@koa/router');\nconst posts = require('./posts');\nconst app = new Koa();\n"
                           "const api = new Router();\napi.use('/api', posts.routes(), posts.allowedMethods());\napp.use(api.routes()).use(api.allowedMethods());\n"}
        self.assertEqual(self.routes(files), ([("GET", "/api/posts/:id", "/:id", True)], []))

    def test_express_unresolved_mounts(self):
        users = self.NODE + "export default router;\n"
        declared = [("GET", "/", "/", False), ("PUT", "/:id", "/:id", False)]
        app = "import users from '%s';\nconst app = express();\napp.use(%s);\n"
        routes, notes = self.routes({"users.ts": users, "app.ts": app % ("./users", "config.prefix, users")})
        self.assertEqual((routes, notes), (declared, ["app.ts:3: mount of users not joined: its prefix is not a literal"]))
        routes, notes = self.routes({"users.ts": users, "app.ts": app % ("./users", "`/${version}/x`, users")})
        self.assertEqual((routes, notes), (declared, ["app.ts:3: mount of users not joined: its prefix is not a literal"]))
        routes, notes = self.routes({"users.ts": users, "app.ts": app % ("./users", "'/x', users(db)")})
        self.assertEqual(routes, declared)
        self.assertIn("app.ts:3: mount of a computed router not joined: the router could not be traced", notes)
        routes, notes = self.routes({"users.ts": users, "app.ts": app % ("@/users", "'/x', users")})
        self.assertEqual(routes, declared)
        self.assertIn("app.ts:3: mount of users not joined: the router could not be traced", notes)

    DJANGO = {
        "site/config/settings.py": 'ROOT_URLCONF = "config.urls"\n',
        "site/config/urls.py": "from django.contrib import admin\nfrom django.urls import include, path\nextra = [path('ping', ping)]\n"
                               "urlpatterns = [\n    path('admin/', admin.site.urls),\n    path('api/catalog/', include('catalog.urls')),\n"
                               "    path('x/', include((extra, 'x'))),\n    path('y/', include([path('z/', missing.view)])),\n]\n",
        "site/catalog/__init__.py": "",
        "site/catalog/urls.py": "from django.urls import path, re_path\nfrom . import views\nfrom .views import BookListView\nurlpatterns = [\n"
                                "    path('books/', csrf_exempt(BookListView.as_view())),\n    path('return/', views.return_loan),\n"
                                "    path('any/', views.anything),\n    re_path(r'^old/$', views.members),\n    path('generic/', views.Generic.as_view()),\n]\n",
        "site/catalog/views.py": "from .base import Base\nclass BookListView(Base):\n    \"\"\"Text\nat the margin.\"\"\"\n    def get(self, request):\n        def post(): ...\n"
                                 "    def helper(self): ...\n    async def delete(self, request): ...\n\n@login_required\n@require_http_methods(['GET', 'POST'])\n"
                                 "def return_loan(request): ...\ndef anything(request): ...\n@api_view(['GET'])\ndef members(request): ...\nclass Generic(ListView):\n    model = Book\n",
        "site/catalog/base.py": "class Base(View):\n    def put(self, request): ...\n",
    }

    def test_django_includes_and_views(self):
        report = self.scan(self.DJANGO)
        rows = [(e["method"], e["route"], e["handler"], e["file"].replace("site/", ""), e["line"]) for e in report["entries"]]
        self.assertEqual(sorted(rows, key=str), sorted([
            ("GET", "/api/catalog/books/", "BookListView.get", "catalog/views.py", 5),
            ("DELETE", "/api/catalog/books/", "BookListView.delete", "catalog/views.py", 8),
            ("PUT", "/api/catalog/books/", "BookListView.put", "catalog/base.py", 2),
            ("GET|POST", "/api/catalog/return/", "return_loan", "catalog/views.py", 12),
            (None, "/api/catalog/any/", "anything", "catalog/views.py", 13),
            ("GET", "/api/catalog/^old/$", "members", "catalog/views.py", 15),
            (None, "/api/catalog/generic/", "Generic", "catalog/views.py", 16),
            (None, "/admin/", "admin.site.urls", "config/urls.py", 5),
            (None, "/x/ping", "ping", "config/urls.py", 3),
            (None, "/y/z/", "missing.view", "config/urls.py", 8)], key=str))
        self.assertNotIn("notes", report)
        self.assertEqual({e["route_joined"] for e in report["entries"]}, {True})
        self.assertIn("^old/$", {e["declared_route"] for e in report["entries"]})

    def test_django_unresolved_includes(self):
        files = dict(self.DJANGO)
        files["site/config/urls.py"] = ("urlpatterns = [\n    path(PREFIX, include('catalog.urls')),\n    path('debug/', include('debug_toolbar.urls')),\n]\n"
                                        "urlpatterns += i18n_patterns(\n    path('home/', home),\n)\n")
        routes, notes = self.routes(files)
        self.assertEqual({(route, joined) for _, route, _, joined in routes},
                         {("books/", False), ("return/", False), ("any/", False), ("^old/$", False), ("generic/", False), ("home/", False)})
        self.assertEqual(notes, [
            "site/config/urls.py:2: mount of urlpatterns not joined: its prefix is not a literal",
            "site/config/urls.py:3: include of debug_toolbar.urls not joined: no such URLconf in the scanned files",
            "site/config/urls.py:6: path inside i18n_patterns not joined: its language prefix is set at run time"])
        files["site/config/urls.py"] = "urlpatterns = [path('a/', a)]\n"  # catalog.urls is no longer included
        routes, notes = self.routes(files)
        self.assertIn((None, "/a/", "a/", True), routes)
        self.assertIn((None, "any/", "any/", False), routes)
        self.assertEqual(notes, ["site/catalog/urls.py:5: no mount of urlpatterns was traced; its routes are shown as declared"])

    def test_rest_framework_router_is_joined(self):
        files = {"shop/urls.py": "from rest_framework import routers\nfrom .views import OrderViewSet\nrouter = routers.DefaultRouter()\n"
                                 "router.register('orders', OrderViewSet)\nurlpatterns = [path('api/', include(router.urls))]\n",
                 "shop/views.py": "class OrderViewSet(ModelViewSet):\n    def list(self, request): ...\n"}
        report = self.scan(files)
        self.assertEqual([(e["route"], e["handler"], e["file"], e["line"]) for e in report["entries"]],
                         [("/api/orders", "OrderViewSet", "shop/views.py", 1)])

    def test_commands_across_files(self):
        files = {"pyproject.toml": '[project.scripts]\ntool = "app.cli:cli"\nrun = "app.cli:main"\ngone = "other.mod:main"\n',
                 "src/app/cli.py": "import typer\ncli = typer.Typer()\n\n@cli.command()\ndef sync(): ...\n@cli.command('purge-old')\ndef purge(): ...\ndef main(): ...\n",
                 "src/app/more.py": "from app.cli import cli\n@cli.command()\ndef extra(): ...\n",
                 "src/one.py": "import click\n@click.command()\ndef only(): ...\n",
                 "shop/management/commands/sync.py": "class Command(BaseCommand):\n    help = 'x'\n\n    def handle(self, *args): ...\n",
                 "setup/pyproject.toml": '[tool.poetry.scripts]\nonly = "one:only"\n', "setup/src/one.py": "import click\n@click.command()\ndef only(): ...\n"}
        rows = [(e["framework"], e["handler"], e.get("name"), e["file"], e["line"]) for e in self.scan(files)["entries"]]
        self.assertEqual(sorted(rows, key=str), sorted([
            ("python-script", "main", "run", "src/app/cli.py", 8),
            ("python-script", "other.mod:main", "gone", "pyproject.toml", 4), ("typer", "sync", None, "src/app/cli.py", 4),
            ("typer", "purge", "purge-old", "src/app/cli.py", 6), ("click", "extra", None, "src/app/more.py", 2),
            ("click", "only", None, "src/one.py", 2), ("django", "Command.handle", "sync", "shop/management/commands/sync.py", 4),
            ("python-script", "only", "only", "setup/src/one.py", 3)], key=str))

    def commands(self, files, **options):
        return [(e["framework"], e["handler"], e.get("name"), e["file"], e["line"], e.get("declared_in"))
                for e in self.scan(files, **options)["entries"] if e["kind"] == "command"]

    def test_package_scripts_that_run_project_files(self):
        scripts = {
            "plain": "node scripts/plain.js", "ts": "tsx src/cli/sync.ts --all", "wrapped": "cross-env NODE_ENV=x ts-node -r dotenv/config ./src/cli/sync.ts",
            "env": "NODE_ENV=x dotenv -e .env -- bun run src/cli/sync.ts", "py": "tsc && python3 tools/load.py", "deno": "deno run --allow-net src/cli/arrow.ts",
            "cd": "cd src/cli && node ../../scripts/plain.js",
            "vite": "vite", "build": "tsc -p .", "lint": "eslint src/cli/sync.ts", "test": "jest", "db": "prisma migrate dev", "next": "next dev",
            "start": "node dist/server.js", "dev": "tsx watch src/server.ts", "eval": "node -e 1 scripts/plain.js", "unit": "node --test scripts/plain.js",
            "missing": "node gone.js", "broken": "node 'x"}
        files = {"web/package.json": json.dumps({"scripts": scripts}, indent=1),
                 "web/scripts/plain.js": "run();\n", "web/src/cli/sync.ts": "import x from 'y';\n\nasync function main() {}\nmain();\n",
                 "web/src/cli/arrow.ts": "// main\nexport const main = async () => {};\n", "web/tools/load.py": "import x\ndef main(): ...\n",
                 "web/src/server.ts": "app.listen(3000);\n", "web/dist/server.js": "app.listen(3000);\n"}
        lines = {name: "web/package.json:{}".format(index) for index, name in enumerate(scripts, 3)}
        expected = {
            ("npm-script", "plain", "plain", "web/scripts/plain.js", 1, lines["plain"]), ("npm-script", "main", "ts", "web/src/cli/sync.ts", 3, lines["ts"]),
            ("npm-script", "main", "wrapped", "web/src/cli/sync.ts", 3, lines["wrapped"]), ("npm-script", "main", "env", "web/src/cli/sync.ts", 3, lines["env"]),
            ("npm-script", "main", "py", "web/tools/load.py", 2, lines["py"]), ("npm-script", "main", "deno", "web/src/cli/arrow.ts", 2, lines["deno"]),
            ("npm-script", "plain", "cd", "web/scripts/plain.js", 1, lines["cd"])}
        found = self.commands(files)
        self.assertEqual((set(found), len(found)), (expected, len(expected)))
        self.assertEqual({row[2] for row in self.commands(files, scopes=["web/tools"])}, {"py"})

    def test_console_script_for_a_group_is_listed_only_without_subcommands(self):
        pyproject = '[project.scripts]\ntool = "app.cli:cli"\n'
        group = "import click\n@click.group()\ndef cli(): ...\n"
        for name, files, handlers in (
                ("decorator", {"app/cli.py": group + "@cli.command()\ndef sync(): ...\n"}, ["sync"]),
                ("other file", {"app/cli.py": group, "app/sub.py": "from app.cli import cli\n@cli.command()\ndef sync(): ...\n"}, ["sync"]),
                ("added", {"app/cli.py": "from app.sub import sync\n" + group + "cli.add_command(sync)\n",
                           "app/sub.py": "import click\n@click.command()\ndef sync(): ...\n"}, ["sync"]),
                ("nested", {"app/cli.py": group + "@cli.group()\ndef db(): ...\n@db.command()\ndef sync(): ...\n"}, ["sync"]),
                ("typer", {"app/cli.py": "import typer\ncli = typer.Typer()\nsub = typer.Typer()\ncli.add_typer(sub, name='s')\n"
                                         "@sub.command()\ndef sync(): ...\n"}, ["sync"]),
                ("no subcommands", {"app/cli.py": group}, ["cli"])):
            with self.subTest(name):
                self.assertEqual([row[1] for row in self.commands(dict(files, **{"pyproject.toml": pyproject}))], handlers)

    def test_path_and_kind_filters_still_see_the_mounts(self):
        files = dict(self.DJANGO, **{"site/cli.py": "if __name__ == '__main__':\n    main()\n"})
        by_urls = self.scan(files, scopes=["site/catalog/urls.py"])
        self.assertEqual(by_urls["scanned"], 1)
        self.assertEqual(len(by_urls["entries"]), 7)
        self.assertTrue(all(e["route"].startswith("/api/catalog/") for e in by_urls["entries"]))
        self.assertEqual({e["file"] for e in self.scan(files, scopes=["site/catalog/base.py"])["entries"]}, {"site/catalog/base.py"})
        files["site/config/urls.py"] = "urlpatterns = [path(P, include('catalog.urls'))]\n"
        self.assertNotIn("notes", self.scan(files, kinds=["command"]))
        self.assertIn("note: site/config/urls.py:1: mount of urlpatterns", tool.render(self.scan(files)))


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        self.write("src/OrderController.java", SPRING)
        self.write("src/tasks.py", "@shared_task\ndef a(): ...\nif __name__ == '__main__':\n    a()\n")
        self.write("tests/test_api.py", '@app.get("/tested")\ndef t(): ...\n')
        self.write("src/OrderControllerTest.java", 'class T { @GetMapping("/t") void t() { } }\n')
        self.write("node_modules/x/index.js", "app.get('/vendored', h);\n")
        self.write("notes.txt", "app.get('/x', h)\n")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_tool(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(["--root", str(self.root)] + list(argv))
        return code, out.getvalue()

    def report(self, *argv):
        code, out = self.run_tool("--json", *argv)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_walk_json_shape_and_test_filter(self):
        report = self.report()
        self.assertEqual(sorted(report), ["counts", "entries", "not_detected", "root", "scanned", "skipped", "skipped_by_reason", "truncated"])
        self.assertEqual((report["scanned"], report["skipped"], report["truncated"]), (2, 2, False))
        self.assertEqual(report["counts"]["by_kind"], {"http": 5, "job": 1, "command": 1})
        self.assertLessEqual({"kind", "framework", "method", "route", "handler", "file", "line"}, set(report["entries"][0]))
        routes = {e["route"] for e in self.report("--include-tests")["entries"]}
        self.assertLessEqual({"/tested", "/t"}, routes)
        self.assertNotIn("/vendored", routes)

    def test_kind_path_and_limit(self):
        self.assertEqual({e["kind"] for e in self.report("--kind", "job", "--kind", "command")["entries"]}, {"job", "command"})
        self.assertEqual({e["file"] for e in self.report("--path", "src/tasks.py")["entries"]}, {"src/tasks.py"})
        report = self.report("--limit", "2")
        self.assertEqual((len(report["entries"]), report["truncated"], report["counts"]["total"]), (2, True, 7))
        self.assertIn("Truncated: showing 2 of 7", self.run_tool("--limit", "2")[1])
        self.assertFalse(self.report("--limit", "7")["truncated"])

    def test_text_output_has_locations_but_no_source(self):
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("GET /orders/{id}  find  src/OrderController.java:9  (spring)", out)
        self.assertIn("7 entry points: http 5, job 1, command 1", out)
        self.assertIn("2 files scanned, 2 skipped (test path 2)", out)
        self.assertIn("not detected", out)
        self.assertNotIn("ResponseEntity", out)

    def test_git_discovery_respects_ignore_and_deleted_files(self):
        for command in (["init", "-q"], ["add", "src"]):
            subprocess.run(["git", "-C", str(self.root)] + command, check=True, capture_output=True)
        self.write(".gitignore", "ignored/\n")
        self.write("ignored/a.py", '@app.get("/ignored")\ndef a(): ...\n')
        self.write("fresh.py", '@app.get("/fresh")\ndef a(): ...\n')
        (self.root / "src/tasks.py").unlink()
        report = self.report()
        routes = {e["route"] for e in report["entries"]}
        self.assertIn("/fresh", routes)
        self.assertNotIn("/ignored", routes)
        self.assertNotIn("src/tasks.py", {e["file"] for e in report["entries"]})
        self.assertEqual(report["skipped_by_reason"], {"excluded folder": 1, "test path": 2})

    def test_large_linked_and_empty(self):
        self.write("big.py", '@app.get("/big")\ndef a(): ...\n' + "#" * tool.MAX_BYTES)
        os.symlink(str(self.root / "src/tasks.py"), str(self.root / "linked.py"))
        self.assertEqual(self.report()["skipped_by_reason"], {"over 512 KiB": 1, "symlink": 1, "test path": 2})
        code, out = self.run_tool("--path", "notes.txt")
        self.assertEqual((code, out.splitlines()[0]), (0, "0 entry points found"))

    def test_usage_errors_exit_2(self):
        for argv in (["--kind", "page"], ["--limit", "0"], ["--path", "missing"], ["--path", ".."], ["--root", str(self.root / "none")]):
            with self.subTest(argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
                tool.main(["--root", str(self.root)] + argv)
            self.assertEqual(stop.exception.code, 2)

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 0)() == 0, "needs enforced file permissions")
    def test_unreadable_file_exits_2_with_the_rest_listed(self):
        locked = self.root / "src/tasks.py"
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o600)
        with redirect_stderr(io.StringIO()) as errors:
            code, out = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("incomplete", errors.getvalue())
        self.assertIn("/orders/{id}", out)


if __name__ == "__main__":
    unittest.main()
