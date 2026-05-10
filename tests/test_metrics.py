from fincode_synth.evaluation.metrics import exact_match, sentence_bleu, syntax_ok_python, syntax_ok_sql


def test_exact_match_normalises_spacing():
    assert exact_match("SELECT * FROM x;", " select   * from x ; ") == 1


def test_python_syntax():
    assert syntax_ok_python("x = 1\ny = x + 2")
    assert not syntax_ok_python("x = ")


def test_sql_syntax():
    assert syntax_ok_sql("SELECT a FROM table_name;")
    assert not syntax_ok_sql("DELETE FROM table_name;")


def test_bleu_nonzero_for_similar_code():
    assert sentence_bleu("x = y + 1", "x = y + 2") > 0
