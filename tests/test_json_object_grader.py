import unittest
from decimal import InvalidOperation, localcontext

from evalforge.contracts import Case, Grade, GradeStatus, Response
from evalforge.graders import JsonObjectGrader


class JsonObjectTests(unittest.TestCase):
    def grade(self, expected: str, actual: str, response_id: str = "ef") -> Grade:
        case = Case("ef", "structured", "prompt", expected, "json_object")
        return JsonObjectGrader().grade(case, Response(response_id, actual))

    def test_structural_comparison(self) -> None:
        for expected, actual, matches in [
            ("{}", " { } ", True),
            ('{"x":[{"b":true,"a":1}],"y":null}', '{"y":null,"x":[{"a":1.0,"b":true}]}', True),
            ('{"x":[1,2]}', '{"x":[2,1]}', False),
            ('{"x":[true]}', '{"x":[1]}', False),
            ('{"x":0.10000000000000001}', '{"x":0.1}', False),
            ('{"x":null}', '{}', False),
        ]:
            with self.subTest(actual=actual):
                status = GradeStatus.PASS if matches else GradeStatus.FAIL
                self.assertEqual(self.grade(expected, actual), Grade("ef", status))

    def test_invalid_input(self) -> None:
        for text, detail in [
            ("{", "Invalid response JSON"), ('{"x":NaN}', "Invalid response JSON"),
            ('{"x":1,"x":2}', "Invalid response JSON"), ("[]", "Response must be a JSON object"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.grade("{}", text), Grade("ef", GradeStatus.FAIL, detail))
                self.assertEqual(self.grade(text, "{}").status, GradeStatus.ERROR)

    def test_wrong_response_id(self) -> None:
        result = self.grade("{}", "{}", "other")
        self.assertEqual((result.case_id, result.status), ("ef", GradeStatus.ERROR))

    def test_unsupported_exponent_is_an_error_with_trap_disabled(self) -> None:
        unsupported = '{"number":1e999999999999999999999999}'
        with localcontext() as context:
            context.traps[InvalidOperation] = False
            self.assertEqual(self.grade(unsupported, "{}").status, GradeStatus.ERROR)
            self.assertEqual(self.grade("{}", unsupported).status, GradeStatus.ERROR)
