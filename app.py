from typing import List, Optional, Dict, Any
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


# Pydantic models for input
class TaskModel(BaseModel):
    name: str
    description: Optional[str] = None


class ConditionModel(BaseModel):
    name: str
    description: Optional[str] = None
    source_task: str
    outcome: str  # e.g., "success" and can extend to "failure" etc.
    target_task_success: str
    target_task_failure: str


class FlowDefinition(BaseModel):
    id: str
    name: str
    start_task: str
    tasks: List[TaskModel]
    conditions: List[ConditionModel]


class FlowRequest(BaseModel):
    flow: FlowDefinition
    initial_payload: Optional[Dict[str, Any]] = None


class TaskResult(BaseModel):
    success: bool
    payload: Optional[Dict[str, Any]] = None
    message: Optional[str] = None


class TaskExecutionLog(BaseModel):
    task_name: str
    success: bool
    message: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None


class FlowResponse(BaseModel):
    flow_id: str
    flow_name: str
    status: str  # "completed", "ended", "error"
    executed_tasks: List[TaskExecutionLog]


# Task implementations
def task1_fetch_data(context: Dict[str, Any]) -> TaskResult:
    """
    Example implementation for 'task1': Fetch data.
    In a real system this could call an API, database, etc.
    Here we simulate success.
    """
    # Simulate fetched data
    data = {"items": [1, 2, 3, 4, 5]}
    context["raw_data"] = data

    return TaskResult(
        success=True,
        payload={"raw_data": data},
        message="Data fetched successfully."
    )


def task2_process_data(context: Dict[str, Any]) -> TaskResult:
    """
    Example implementation for 'task2': Process data.
    We will square each number in 'raw_data.items'.
    """
    raw = context.get("raw_data")
    if not raw or "items" not in raw:
        return TaskResult(
            success=False,
            payload=None,
            message="No raw_data found in context."
        )

    processed_items = [x * x for x in raw["items"]]
    processed_data = {"processed_items": processed_items}
    context["processed_data"] = processed_data

    return TaskResult(
        success=True,
        payload=processed_data,
        message="Data processed successfully."
    )


def task3_store_data(context: Dict[str, Any]) -> TaskResult:
    """
    Example implementation for 'task3': Store data.
    Here we only simulate storing by printing or marking in context.
    """
    processed = context.get("processed_data")
    if not processed:
        return TaskResult(
            success=False,
            payload=None,
            message="No processed_data found in context."
        )

    # For now we just mark it as "stored"
    context["stored"] = True

    return TaskResult(
        success=True,
        payload={"stored": True},
        message="Data stored successfully."
    )


# Registry mapping task name -> implementation function
TASK_REGISTRY = {
    "task1": task1_fetch_data,
    "task2": task2_process_data,
    "task3": task3_store_data,
}


# Flow Manager
class FlowManager:
    def __init__(self, flow: FlowDefinition, initial_payload: Optional[Dict[str, Any]] = None):
        self.flow = flow
        self.context: Dict[str, Any] = initial_payload or {}
        self.task_map = {t.name: t for t in flow.tasks}
        # For quick lookup: source_task -> condition
        self.condition_map = {c.source_task: c for c in flow.conditions}

    def execute(self, max_steps: int = 100) -> FlowResponse:
        if self.flow.start_task not in self.task_map:
            raise ValueError(f"Start task '{self.flow.start_task}' is not defined in tasks.")

        executed_logs: List[TaskExecutionLog] = []
        current_task_name = self.flow.start_task
        steps = 0

        while current_task_name != "end":
            steps += 1
            if steps > max_steps:
                raise ValueError("Maximum steps exceeded. Possible infinite loop in flow definition.")

            # Get task definition
            if current_task_name not in self.task_map:
                raise ValueError(f"Task '{current_task_name}' is not defined in tasks.")

            # Find implementation
            task_func = TASK_REGISTRY.get(current_task_name)
            if not task_func:
                # For generic flows, you could implement a default or raise error
                raise ValueError(f"No implementation found for task '{current_task_name}'.")

            # Execute task
            result: TaskResult = task_func(self.context)

            # Log execution
            executed_logs.append(
                TaskExecutionLog(
                    task_name=current_task_name,
                    success=result.success,
                    message=result.message,
                    payload=result.payload,
                )
            )

            # Decide next step based on conditions
            condition = self.condition_map.get(current_task_name)

            if not condition:
                # No further condition => end the flow
                current_task_name = "end"
                break

            expected_outcome = condition.outcome.lower()  # e.g., "success"
            # Simple mapping: success -> True, anything else -> False
            outcome_bool = expected_outcome == "success"

            if result.success == outcome_bool:
                next_task = condition.target_task_success
            else:
                next_task = condition.target_task_failure

            if next_task == "end":
                current_task_name = "end"
                break
            else:
                current_task_name = next_task

        # Decide final status
        # If last executed task success and flow reached end via condition, call it "completed"
        final_status = "completed" if executed_logs and executed_logs[-1].success else "ended"

        return FlowResponse(
            flow_id=self.flow.id,
            flow_name=self.flow.name,
            status=final_status,
            executed_tasks=executed_logs,
        )


# FastAPI app + endpoints
app = FastAPI(title="Flow Manager Microservice",
              description="Executes flows of tasks with conditions defined in JSON.",
              version="1.0.0")


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/run-flow", response_model=FlowResponse)
def run_flow(request: FlowRequest):
    """
    Run a flow defined in JSON. Example body:
    """
    try:
        manager = FlowManager(flow=request.flow, initial_payload=request.initial_payload)
        response = manager.execute()
        return response
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {ex}")
