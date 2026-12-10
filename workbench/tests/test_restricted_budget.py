"""Operation limits apply to an invocation, not the lifetime of a concept."""
import unittest

import networkx as nx

from core import TemporalGraphTransformation
from workbench.sandbox.restricted import CodeError, Interpreter


CODE = '''
from core import TemporalGraphTransformation
class Concept(TemporalGraphTransformation):
    def propertyValue(self, x):
        total = 0
        for step in range(1000):
            total += 1
        return total

    def transformGraph(self, graph, delta):
        for step in range(100):
            value = self.propertyValue(graph)
        return graph.copy()
'''


class OperationBudgetTests(unittest.TestCase):
    def test_independent_measurements_do_not_exhaust_lifetime_budget(self):
        concept = Interpreter(CODE, TemporalGraphTransformation).instance
        for call in range(100):
            self.assertEqual(concept.propertyValue(nx.Graph()), 1000)

    def test_nested_calls_share_budget_and_next_call_recovers(self):
        concept = Interpreter(CODE, TemporalGraphTransformation).instance
        with self.assertRaisesRegex(CodeError, 'Operation budget exceeded'):
            concept.transformGraph(nx.Graph(), 0.1)
        self.assertEqual(concept.propertyValue(nx.Graph()), 1000)

    def test_recursion_limit_does_not_poison_next_call(self):
        code = CODE.replace(
            'for step in range(100):\n            value = self.propertyValue(graph)',
            'return self.transformGraph(graph, delta)',
        )
        concept = Interpreter(code, TemporalGraphTransformation).instance
        with self.assertRaisesRegex(CodeError, 'Recursive calls are too deep'):
            concept.transformGraph(nx.Graph(), 0.1)
        self.assertEqual(concept.propertyValue(nx.Graph()), 1000)


if __name__ == '__main__':
    unittest.main()
