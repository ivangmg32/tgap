"""Exercise supported custom-code syntax and its resource boundaries."""
import textwrap
import unittest

import networkx as nx

from core import TemporalGraphTransformation
from workbench.sandbox.restricted import CodeError, Interpreter


def interpreter(body):
    code = '''from core import TemporalGraphTransformation
import networkx as nx
class Concept(TemporalGraphTransformation):
    def transformGraph(self, graph, delta):
        return graph.copy()
    def propertyValue(self, x):
'''
    return Interpreter(code + textwrap.indent(textwrap.dedent(body), '        '),
                       TemporalGraphTransformation)


class RestrictedLanguageTests(unittest.TestCase):
    def test_dictionary_comprehension_matches_documented_language(self):
        code = interpreter('''
            labels = {node: node * 2 for node in range(5) if node > 1}
            return sum(labels.values())
        ''')
        self.assertEqual(code.instance.propertyValue(nx.Graph()), 18)

    def test_break_continue_nested_loops_and_loop_else(self):
        code = interpreter('''
            total = 0
            for _ in range(3):
                for value in range(5):
                    if value == 0:
                        continue
                    if value == 2:
                        break
                    total += value
                else:
                    total += 100
            else:
                total += 10
            return total
        ''')
        self.assertEqual(code.instance.propertyValue(nx.Graph()), 13)

    def test_loop_control_outside_a_loop_is_rejected(self):
        for statement in ('break', 'continue'):
            with self.subTest(statement=statement):
                with self.assertRaisesRegex(CodeError, 'inside a for loop'):
                    interpreter(statement)

    def test_private_access_stays_blocked(self):
        for expression in ('x.__class__', 'x._', '_private'):
            with self.subTest(expression=expression):
                with self.assertRaisesRegex(CodeError, 'Private attributes'):
                    interpreter('return ' + expression)

    def test_graph_helpers_match_networkx(self):
        graphs = [nx.Graph(), nx.path_graph(5), nx.cycle_graph(5),
                  nx.disjoint_union(nx.cycle_graph(4), nx.empty_graph(2))]
        for graph in graphs:
            for expression, expected in (
                ('len(nx.cycle_basis(x))', len(nx.cycle_basis(graph))),
                ('nx.number_connected_components(x)', nx.number_connected_components(graph)),
                ('len(nx.connected_components(x))', nx.number_connected_components(graph)),
                ('len(nx.non_edges(x))', len(list(nx.non_edges(graph)))),
                ('len(nx.isolates(x))', len(list(nx.isolates(graph)))),
            ):
                with self.subTest(expression=expression, edges=list(graph.edges())):
                    self.assertEqual(interpreter('return ' + expression).instance.propertyValue(graph), expected)
        graph = nx.disjoint_union(nx.path_graph(3), nx.path_graph(2))
        self.assertEqual(interpreter('return int(nx.has_path(x, 0, 2))').instance.propertyValue(graph), 1)
        self.assertEqual(interpreter('return int(nx.has_path(x, 0, 3))').instance.propertyValue(graph), 0)

    def test_native_helpers_cannot_bypass_operation_budget(self):
        code = interpreter('''
            for _ in range(4000):
                cycles = nx.cycle_basis(x)
            return 0
        ''')
        with self.assertRaisesRegex(CodeError, 'Operation budget exceeded'):
            code.instance.propertyValue(nx.cycle_graph(20))

    def test_native_iterators_obey_collection_limit(self):
        code = interpreter('return len(nx.non_edges(x))')
        with self.assertRaisesRegex(CodeError, 'Collection limit exceeded'):
            code.instance.propertyValue(nx.empty_graph(150))

    def test_mutations_obey_collection_limit(self):
        for construct, mutation in (('list(range(10000))', 'append(10000)'),
                                    ('set(range(10000))', 'add(10000)')):
            with self.subTest(construct=construct):
                code = interpreter(f'values = {construct}\nvalues.{mutation}\nreturn len(values)')
                with self.assertRaisesRegex(CodeError, 'Collection limit exceeded'):
                    code.instance.propertyValue(nx.Graph())

    def test_bad_nested_arguments_do_not_poison_next_call(self):
        code = interpreter('''
            if x.number_of_nodes() > 0:
                return self.propertyValue()
            return 1
        ''')
        with self.assertRaisesRegex(CodeError, 'Check the arguments'):
            code.instance.propertyValue(nx.path_graph(3))
        self.assertEqual(code.depth, 0)
        self.assertEqual(code.instance.propertyValue(nx.Graph()), 1)


if __name__ == '__main__':
    unittest.main()
