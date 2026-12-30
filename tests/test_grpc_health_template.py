"""The gRPC starter must not advertise an application RPC as standard health."""

import re
import tempfile
import unittest
from importlib.resources import files
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1] / "skills/api-design/templates/grpc/service.proto"


class GrpcHealthTemplateTests(unittest.TestCase):
    def test_application_template_defers_to_standard_health_service(self):
        source = TEMPLATE.read_text(encoding="utf-8")
        declarations = re.sub(r"//[^\n]*", "", source)
        self.assertNotRegex(declarations, r"\bservice\s+Health\s*\{")
        self.assertIn("grpc.health.v1.Health", source)
        self.assertIn("https://grpc.io/docs/guides/health-checking/", source)

    def test_compiled_service_paths_do_not_collide_with_standard_health(self):
        try:
            from google.protobuf import descriptor_pb2
            from grpc_health.v1 import health_pb2
            from grpc_tools import protoc
        except ImportError:
            self.skipTest("install grpcio-tools and grpcio-health-checking for descriptor validation")

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "service.desc"
            result = protoc.main([
                "grpc_tools.protoc",
                "-I" + str(TEMPLATE.parent),
                "-I" + str(files("grpc_tools").joinpath("_proto")),
                "--descriptor_set_out=" + str(output),
                str(TEMPLATE),
            ])
            self.assertEqual(result, 0)
            descriptors = descriptor_pb2.FileDescriptorSet.FromString(output.read_bytes())
        app = next(file for file in descriptors.file if file.name == TEMPLATE.name)
        rpc_paths = {
            f"/{app.package}.{service.name}/{method.name}"
            for service in app.service
            for method in service.method
        }
        official = health_pb2.DESCRIPTOR.services_by_name["Health"]
        standard_path = f"/{official.full_name}/{official.methods_by_name['Check'].name}"

        self.assertEqual(standard_path, "/grpc.health.v1.Health/Check")
        self.assertNotIn(f"/{app.package}.Health/Check", rpc_paths)
        self.assertNotIn(f"/{app.package}.Health/Watch", rpc_paths)
        self.assertIn("/api.v1.UserService/GetUser", rpc_paths)
        self.assertIn("/api.v1.OrderService/GetOrder", rpc_paths)
