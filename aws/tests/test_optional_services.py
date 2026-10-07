"""Offline contracts for the canonical on-demand AWS adapter boundary."""
from __future__ import annotations

import io
import json
import unittest
from unittest.mock import Mock, patch

from aws.optional_services import service_adapter as adapter


MANIFEST = {
    "run_id": "run-123",
    "input_s3_uri": "s3://nba-bucket/raw/run-123.mp4",
    "output_prefix": "s3://nba-bucket/staging/run-123/",
}


class OptionalServiceAdapterTests(unittest.TestCase):
    @patch("aws.optional_services.service_adapter._client")
    def test_textract_reads_manifest_object(self, client_factory):
        client = Mock()
        client.detect_document_text.return_value = {"Blocks": [{"BlockType": "LINE", "Text": "15"}]}
        client_factory.return_value = client

        blocks = adapter.detect_textract_text(MANIFEST)

        self.assertEqual(blocks[0]["Text"], "15")
        client.detect_document_text.assert_called_once_with(
            Document={"S3Object": {"Bucket": "nba-bucket", "Name": "raw/run-123.mp4"}}
        )

    @patch("aws.optional_services.service_adapter._client")
    def test_sns_message_is_run_scoped(self, client_factory):
        client = Mock()
        client.publish.return_value = {"MessageId": "msg-1"}
        client_factory.return_value = client

        message_id = adapter.publish_sns_notification(
            MANIFEST, topic_arn="arn:aws:sns:us-east-1:123:run", message="DONE"
        )

        self.assertEqual(message_id, "msg-1")
        payload = json.loads(client.publish.call_args.kwargs["Message"])
        self.assertEqual(payload["run_id"], "run-123")
        self.assertEqual(payload["message"], "DONE")

    @patch("aws.optional_services.service_adapter._client")
    def test_sagemaker_endpoint_carries_run_id(self, client_factory):
        client = Mock()
        client.invoke_endpoint.return_value = {"Body": io.BytesIO(b'{"ok":true}')}
        client_factory.return_value = client

        body = adapter.invoke_sagemaker_endpoint(
            MANIFEST, endpoint_name="nba-cv", payload='{"frame": 1}'
        )

        self.assertEqual(body, b'{"ok":true}')
        self.assertEqual(client.invoke_endpoint.call_args.kwargs["CustomAttributes"], "run_id=run-123")

    @patch("aws.optional_services.service_adapter._client")
    def test_eks_scaling_and_validation(self, client_factory):
        client = Mock()
        client.update_nodegroup_config.return_value = {"update": {"id": "upd-1"}}
        client_factory.return_value = client

        self.assertEqual(
            adapter.scale_eks_nodegroup(
                cluster_name="nba", nodegroup_name="gpu", desired_size=0, min_size=0, max_size=2
            ),
            "upd-1",
        )
        with self.assertRaises(ValueError):
            adapter.scale_eks_nodegroup(cluster_name="nba", nodegroup_name="gpu", desired_size=-1)


if __name__ == "__main__":
    unittest.main()
