from __future__ import annotations

import ast
import operator
from typing import Any, Mapping


_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
_COMPARE_OPERATORS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda left, right: left in right,
    ast.NotIn: lambda left, right: left not in right,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}


def evaluate_expression(node: ast.AST, variables: Mapping[str, Any]) -> Any:
    """Evaluate only the small AST accepted by alert and screener validators."""
    if isinstance(node, ast.Expression):
        return evaluate_expression(node.body, variables)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise ValueError(f"Unknown expression name: {node.id}")
        return variables[node.id]
    if isinstance(node, ast.List):
        return [evaluate_expression(item, variables) for item in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(evaluate_expression(item, variables) for item in node.elts)
    if isinstance(node, ast.Dict):
        return {
            evaluate_expression(key, variables): evaluate_expression(value, variables)
            for key, value in zip(node.keys, node.values, strict=True)
        }
    if isinstance(node, ast.Subscript):
        return evaluate_expression(node.value, variables)[evaluate_expression(node.slice, variables)]
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(bool(evaluate_expression(item, variables)) for item in node.values)
        if isinstance(node.op, ast.Or):
            return any(bool(evaluate_expression(item, variables)) for item in node.values)
        raise ValueError("Unsupported boolean operator")
    if isinstance(node, ast.UnaryOp):
        operand = evaluate_expression(node.operand, variables)
        if isinstance(node.op, ast.Not):
            return not operand
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return +operand
        raise ValueError("Unsupported unary operator")
    if isinstance(node, ast.BinOp):
        operation = _BINARY_OPERATORS.get(type(node.op))
        if operation is None:
            raise ValueError("Unsupported binary operator")
        return operation(evaluate_expression(node.left, variables), evaluate_expression(node.right, variables))
    if isinstance(node, ast.Compare):
        left = evaluate_expression(node.left, variables)
        for operation_node, comparator in zip(node.ops, node.comparators, strict=True):
            operation = _COMPARE_OPERATORS.get(type(operation_node))
            if operation is None:
                raise ValueError("Unsupported comparison operator")
            right = evaluate_expression(comparator, variables)
            if not operation(left, right):
                return False
            left = right
        return True
    raise ValueError(f"Unsupported expression node: {type(node).__name__}")
