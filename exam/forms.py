from django import forms
from django.forms import inlineformset_factory
from .models import Exam, Question, Option


# ---------------- EXAM FORM ----------------
class ExamForm(forms.ModelForm):
    class Meta:
        model = Exam
        fields = ['title', 'description', 'total_marks', 'duration']

        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Python Basics'
            }),

            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Topics covered...'
            }),

            'total_marks': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': '100'
            }),

            'duration': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Minutes'
            }),
        }


# ---------------- QUESTION FORM ----------------
class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ['question_text', 'question_type', 'marks']

        widgets = {
            'question_text': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Enter question'
            }),

            'question_type': forms.Select(attrs={
                'class': 'form-select'
            }),

            'marks': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Marks'
            }),
        }


# ---------------- OPTION FORM ----------------
class OptionForm(forms.ModelForm):
    class Meta:
        model = Option
        fields = ['option_text', 'is_correct']

        widgets = {
            'option_text': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Option text'
            }),

            'is_correct': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }

    def clean_option_text(self):
        text = self.cleaned_data.get('option_text')
        if not text:
            raise forms.ValidationError("Option cannot be empty")
        return text


# ---------------- OPTION FORMSET (IMPORTANT) ----------------
OptionFormSet = inlineformset_factory(
    Question,
    Option,
    form=OptionForm,
    extra=4,   # number of options shown
    can_delete=False
)