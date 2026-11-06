"""Language switching must preserve grading data and keep student feedback independent."""
import ast
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import re
from string import Formatter

from streamlit.testing.v1 import AppTest

from canvas_ta.config import Settings
from canvas_ta.feedback_mail import prepare_messages
from canvas_ta.i18n import EN, current_language, language_context, t, translate

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'canvas_ta/review_ui.py'


def fields(template):
    return {field for _, field, _, _ in Formatter().parse(template) if field is not None}


def test_catalogue_covers_ui_strings_and_preserves_template_fields():
    for chinese, english in EN.items():
        assert fields(chinese) == fields(english), chinese
    for name in ('workbench_ui.py', 'review_ui.py'):
        tree = ast.parse((ROOT / 'canvas_ta' / name).read_text())
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 't'
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                assert node.args[0].value in EN, node.args[0].value
    assert translate('表格编码无法识别，请保存为 UTF-8 CSV', language='en') == 'Unknown table encoding. Save the file as UTF-8 CSV.'
    assert translate('花名册学号重复: 12345', language='en') == 'Duplicate student ID in roster: 12345'


def test_language_context_is_isolated_between_sessions():
    def render(language):
        with language_context(language):
            return [t('课程号') for _ in range(50)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        chinese, english = list(pool.map(render, ['zh', 'en']))
    assert set(chinese) == {'课程号'} and set(english) == {'Course ID'}
    assert current_language() == 'zh'


def test_setup_switches_language_without_losing_drafts(tmp_path, monkeypatch):
    import canvas_ta.local_setup as setup
    monkeypatch.setattr(setup, 'CONFIG_PATH', tmp_path / 'preferences.json')
    app = AppTest.from_file(APP, default_timeout=20).run()
    app.button(key='ui_lang_en').click().run()
    assert not app.exception
    assert app.button(key='setup_choose_grade').label == 'Grade new homework →'
    app.button(key='setup_choose_grade').click().run()
    assert app.selectbox(key='setup_feedback_language').value == 'English'
    app.text_input(key='setup_course').set_value('LANG101')
    app.text_input(key='setup_llm_api_key').set_value('fake-session-secret')
    app.text_area(key='setup_grading_prompt').set_value('Custom teacher instructions stay unchanged.')
    app.selectbox(key='setup_feedback_language').select('中文')
    app.button(key='setup_next_0').click().run()
    app.button(key='setup_next_1').click().run()
    assert app.session_state.setup_navigation == '03 Models'
    app.button(key='ui_lang_zh').click().run()
    assert not app.exception
    assert app.session_state.setup_navigation == '03 模型设置'
    assert app.text_input(key='setup_course').value == 'LANG101'
    assert app.text_input(key='setup_llm_api_key').value == 'fake-session-secret'
    assert app.selectbox(key='setup_feedback_language').value == '中文'
    assert app.text_area(key='setup_grading_prompt').value == 'Custom teacher instructions stay unchanged.'
    app.button(key='ui_lang_en').click().run()
    assert not app.exception
    assert app.session_state.setup_navigation == '03 Models'
    assert app.selectbox(key='setup_feedback_language').value == '中文'
    assert app.text_input(key='setup_course').label == 'Course ID'
    # Application controls/instructions are translated; user input and the Chinese language button are exempt.
    for group in (app.text_input, app.text_area, app.selectbox, app.button):
        for widget in group:
            if widget.key == 'ui_lang_zh':
                continue
            assert not re.search('[\u3400-\u9fff]', widget.label), widget.label


def test_review_language_switch_preserves_unsaved_teacher_edits(tmp_path, monkeypatch):
    import canvas_ta.local_setup as setup
    folder = tmp_path / 'saved'
    folder.mkdir()
    for name, sid in [('A', '200000001'), ('B', '200000002')]:
        data = {'student_name': name, 'user_id': sid, 'approved': False,
                'course_id': 'LANG101', 'assignment_id': 'A1',
                'submission_source': 'local_vision', 'extract_route': 'vision', 'student_answer_text': f'OCR data for {name}',
                'grading': {'total_score': 85, 'overall_comment': 'Original feedback.',
                            'items': [{'question_no': '1', 'score': 85, 'max_score': 100}]}}
        (folder / f'{name}.json').write_text(json.dumps(data))
    monkeypatch.setattr(setup, 'CONFIG_PATH', tmp_path / 'preferences.json')
    setup.CONFIG_PATH.write_text(json.dumps({'results_dir': str(folder)}))
    app = AppTest.from_file(APP, default_timeout=20).run()
    app.button(key='ui_lang_en').click().run()
    app.button(key='setup_choose_review').click().run()
    app.button(key='setup_open_review').click().run()
    assert not app.exception
    app.selectbox(key='quick_student_selector').select('B').run()
    assert next(field for field in app.text_area if field.label == 'Original OCR text').value == 'OCR data for B'
    app.text_input(key='mail_host').set_value('smtp.example.edu')
    app.text_input(key='mail_username').set_value('teacher')
    score = next(field for field in app.number_input if field.label == 'Total score (editable)')
    comment = next(field for field in app.text_area if field.label == 'Overall feedback (editable)')
    score.set_value(88)
    comment.set_value('Unsaved teacher feedback.')
    app.button(key='ui_lang_zh').click().run()
    assert not app.exception
    assert app.selectbox(key='quick_student_selector').value == 'B'
    assert app.text_input(key='mail_host').value == 'smtp.example.edu'
    assert app.text_input(key='mail_username').value == 'teacher'
    assert next(field for field in app.text_area if field.label == 'OCR 原文').value == 'OCR data for B'
    assert next(field for field in app.number_input if field.label == '总分（可手动修改）').value == 88
    assert next(field for field in app.text_area if field.label == '总评（可编辑）').value == 'Unsaved teacher feedback.'
    app.button(key='ui_lang_en').click().run()
    assert not app.exception
    assert next(field for field in app.number_input if field.label == 'Total score (editable)').value == 88
    assert next(field for field in app.text_area if field.label == 'Overall feedback (editable)').value == 'Unsaved teacher feedback.'
    assert json.loads((folder / 'B.json').read_text())['grading']['total_score'] == 85
    assert app.dataframe[0].value.iloc[0]['Status'] == 'Pending review'


def test_feedback_default_is_english_independent_of_ui_language():
    assert Settings().feedback_language == 'English'
    record = {'student_name': 'Student', 'user_id': '200000001', 'approved': True,
              'course_id': 'LANG101', 'assignment_id': 'A1',
              'grading': {'total_score': 85, 'overall_comment': 'Q2: check the sign.'}}
    with language_context('zh'):
        messages = prepare_messages([record], {'200000001': 'student@example.edu'}, 'teacher@example.edu')
    assert 'Dear Student' in messages[0]['body']
    assert 'Grade: 85' in messages[0]['body'] and 'Feedback: Q2' in messages[0]['body']
    assert 'Grading feedback' in messages[0]['subject']
