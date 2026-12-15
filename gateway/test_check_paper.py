import io
import os
from contextlib import redirect_stdout
from unittest import TestCase, main
from unittest.mock import patch, Mock
from check_paper import check


@patch.dict(os.environ, {"QD_PAPER_KEY_ID":"dummy-id","QD_PAPER_SECRET_KEY":"dummy-secret"}, clear=True)
@patch("http.client.HTTPSConnection")
class ReadOnly(TestCase):
    def test_get_only(self, conn):
        client = conn.return_value
        client.getresponse.side_effect = [
            Mock(status=200, read=lambda:b'{"cash":"100000","equity":"100000","currency":"USD"}'),
            Mock(status=200, read=lambda:b'[]')]
        with redirect_stdout(io.StringIO()) as out:
            check()
        self.assertEqual([c.args for c in client.request.call_args_list],
                         [("GET","/v2/account"),("GET","/v2/positions")])
        self.assertEqual([c.args[0] for c in conn.call_args_list],["paper-api.alpaca.markets"]*2)
        self.assertNotIn("dummy",out.getvalue())
        self.assertIn("100,000.00",out.getvalue())

    def test_redirect(self, conn):
        conn.return_value.getresponse.return_value.status=302
        with self.assertRaises(SystemExit):
            check()
        conn.return_value.request.assert_called_once()

    def test_missing(self, conn):
        del os.environ["QD_PAPER_KEY_ID"]
        with self.assertRaises(SystemExit):
            check()
        conn.assert_not_called()


if __name__=="__main__":
    main()
