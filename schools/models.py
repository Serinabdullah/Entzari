from django.db import models


class School(models.Model):
    name = models.CharField("اسم المدرسة", max_length=200)
    code = models.CharField("رمز المدرسة", max_length=20, unique=True)
    is_active = models.BooleanField("نشطة", default=True)
    is_dummy = models.BooleanField("بيانات وهمية", default=False)

    class Meta:
        verbose_name = "مدرسة"
        verbose_name_plural = "المدارس"
        ordering = ["name"]

    def __str__(self):
        return self.name
