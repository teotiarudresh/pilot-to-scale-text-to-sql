"""Public task projections. These are data adapters, not full benchmark harnesses."""


def analytics_input(row):
    return {key:row[key] for key in ('question_id','db_id','question','evidence')}


def engineering_input(row):
    # Allowlist; excludes target patch, test patch, evaluator scripts and labels.
    return {key:row[key] for key in ('instance_id','repo','base_commit','problem_statement')}


def support_simulator_input(row):
    # User scenario belongs to simulator, not wholesale to the support agent.
    return {'task_id':row['id'],'user_scenario':row['user_scenario']}
