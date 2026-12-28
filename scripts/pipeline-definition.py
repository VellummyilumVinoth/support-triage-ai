"""Emit the SageMaker Pipelines definition for one release.

Adapted from rav94/sagemaker-ai-signal-to-action-workshop (MIT). Own changes: the
single billing-recall condition is replaced by the multi-metric gate read from
config/release-criteria.json (one pipeline parameter per threshold), and the
dataset is the support-ticket CSV.
"""

import json
from pathlib import Path
import sys

CRITERIA = json.loads(
    (Path(__file__).resolve().parents[1] / "config/release-criteria.json").read_text()
)


(
    bucket, dataset_uri, training_image, serving_image, job_role,
    package_group, version, training_type, evaluation_type, serving_type,
) = sys.argv[1:]

model_uri = {"Get": "Steps.TrainModel.ModelArtifacts.S3ModelArtifacts"}
report_prefix = {
    "Std:Join": {
        "On": "/",
        "Values": [f"s3://{bucket}/evaluation-output", {"Get": "Execution.PipelineExecutionId"}],
    }
}
report_uri = {
    "Std:Join": {
        "On": "/",
        "Values": [*report_prefix["Std:Join"]["Values"], "evaluation.json"],
    }
}

training = {
    "Name": "TrainModel",
    "Type": "Training",
    "Arguments": {
        "RoleArn": job_role,
        "AlgorithmSpecification": {"TrainingImage": training_image, "TrainingInputMode": "File"},
        "InputDataConfig": [{
            "ChannelName": "train",
            "DataSource": {"S3DataSource": {
                "S3DataType": "S3Prefix",
                "S3Uri": dataset_uri,
                "S3DataDistributionType": "FullyReplicated",
            }},
        }],
        "OutputDataConfig": {"S3OutputPath": f"s3://{bucket}/training-output"},
        "ResourceConfig": {"InstanceType": training_type, "InstanceCount": 1, "VolumeSizeInGB": 10},
        "StoppingCondition": {"MaxRuntimeInSeconds": 900},
        "Environment": {
            "WORKSHOP_MODEL_VERSION": version,
            "WORKSHOP_EVALUATE_SEPARATELY": "true",
        },
        "EnableNetworkIsolation": True,
    },
}


def processing_input(name, uri):
    return {
        "InputName": name,
        "S3Input": {
            "S3Uri": uri,
            "LocalPath": f"/opt/ml/processing/{name}",
            "S3DataType": "S3Prefix",
            "S3InputMode": "File",
            "S3DataDistributionType": "FullyReplicated",
        },
    }


evaluation = {
    "Name": "EvaluateModel",
    "Type": "Processing",
    "PropertyFiles": [{
        "PropertyFileName": "EvaluationReport",
        "OutputName": "evaluation",
        "FilePath": "evaluation.json",
    }],
    "Arguments": {
        "RoleArn": job_role,
        "AppSpecification": {
            "ImageUri": training_image,
            "ContainerEntrypoint": ["python", "/opt/program/evaluate.py"],
            "ContainerArguments": [
                "--model", "/opt/ml/processing/model/model.tar.gz",
                "--data", "/opt/ml/processing/data/tickets.csv",
                "--report", "/opt/ml/processing/evaluation/evaluation.json",
            ],
        },
        "ProcessingInputs": [processing_input("model", model_uri), processing_input("data", dataset_uri)],
        "ProcessingResources": {
            "ClusterConfig": {"InstanceCount": 1, "InstanceType": evaluation_type, "VolumeSizeInGB": 10}
        },
        "ProcessingOutputConfig": {"Outputs": [{
            "OutputName": "evaluation",
            "S3Output": {
                "S3Uri": report_prefix,
                "LocalPath": "/opt/ml/processing/evaluation",
                "S3UploadMode": "EndOfJob",
            },
        }]},
        "NetworkConfig": {"EnableNetworkIsolation": True},
        "StoppingCondition": {"MaxRuntimeInSeconds": 900},
    },
}
register = {
    "Name": "RegisterCandidate",
    "Type": "RegisterModel",
    "Arguments": {
        "ModelPackageGroupName": package_group,
        "ModelPackageDescription": f"Support-ticket router release {version}",
        "ModelApprovalStatus": "PendingManualApproval",
        "SkipModelValidation": "All",
        "CustomerMetadataProperties": {"ReleaseVersion": version},
        "InferenceSpecification": {
            "Containers": [{"Image": serving_image, "ModelDataUrl": model_uri}],
            "SupportedContentTypes": ["application/json"],
            "SupportedResponseMIMETypes": ["application/json"],
            "SupportedRealtimeInferenceInstanceTypes": [serving_type],
        },
        "ModelMetrics": {"ModelQuality": {
            "Statistics": {"ContentType": "application/json", "S3Uri": report_uri},
        }},
    },
}
gate = {
    "Name": "CheckReleaseCriteria",
    "Type": "Condition",
    "Arguments": {
        # SageMaker ANDs every condition in this list.
        "Conditions": [{
            "Type": "GreaterThanOrEqualTo",
            "LeftValue": {"Std:JsonGet": {
                "PropertyFile": {"Get": "Steps.EvaluateModel.PropertyFiles.EvaluationReport"},
                "Path": condition["metric"],
            }},
            "RightValue": {"Get": f"Parameters.{condition['name']}"},
        } for condition in CRITERIA["conditions"]],
        "IfSteps": [register],
        "ElseSteps": [{
            "Name": "RejectBelowThreshold",
            "Type": "Fail",
            "Arguments": {"ErrorMessage": "Candidate failed config/release-criteria.json; it was not registered."},
        }],
    },
}

print(json.dumps({
    "Version": "2020-12-01",
    "Parameters": [{
        "Name": condition["name"],
        "Type": "Float",
        "DefaultValue": condition["threshold"],
        "Description": condition["why"],
    } for condition in CRITERIA["conditions"]],
    "Steps": [training, evaluation, gate],
}, indent=2))
