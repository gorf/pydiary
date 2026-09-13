# -*- coding: utf-8 -*-
from django.conf.urls import *
from django.conf import settings
from django.contrib import admin
from django.conf.urls import include, patterns, url

from blog import feeds
from blog.models import Post

admin.autodiscover()

info_dict = {
    'queryset': Post.objects.all(),
    'date_field': 'pubdate',
}
urlpatterns = patterns('',                       
                       #('^admin/(.*)', admin.site.root),                                                  
                        url(r'^admin/', include(admin.site.urls)),

                        url(r'^utils/vcode/$', 'utils.validatecode.get_validatecode_img', name='validate_code'),  
                        )


# url for debug_toolbar
#if settings.DEBUG:
#    import debug_toolbar
#    urlpatterns += patterns('',
#        url(r'^__debug__/', include(debug_toolbar.urls)),
#    )


# url for static
if settings.DEBUG:
    urlpatterns += patterns('',
                            (r'^media/(?P<path>.*)$', 'django.views.static.serve',
                {'document_root': settings.STATIC_PATH}),
                            )
# 始终由 Django 提供 /static/（lighttpd rewrite 有问题时使用）
from django.conf.urls.static import static
urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
#urls for wap
urlpatterns += patterns('',                        
                        (r'^wap/*',include('wap.urls')),
                        #wap pre url
                        url(r'wap','wap.views.index',name='wap_pre'),
                        )

# url for todo
urlpatterns += patterns('todo.views',
                        url(r'^todo/$','index',name='todo'),
                        (r'^todo/task/add/', 'task_add'),
                        (r'^todo/task/done/','task_done'),
                        (r'^todo/task/undone/','task_undone'),
                        (r'^todo/task/delete/','task_del'),
                        (r'^todo/project/add/', 'project_add'),
                        (r'^todo/project/delete/', 'project_del'),
                        (r'^todo/project/change_type/', 'project_chg_type'),                        
                        )

# url for filemanager
urlpatterns += patterns('',                        
                        url(r'^filemanager/(?P<p>.*)$','filemanager.views.index',name='filemanager'),                        
                        )
#urls for feeds（Django 1.5+ 用 Feed 实例，不再使用旧版 feed_dict）
urlpatterns += patterns('',
                        url(r'^feeds/rss/$', feeds.RssLatestPosts(), name='feeds_rss'),
                        url(r'^feeds/atom/$', feeds.AtomLatestPosts(), name='feeds_atom'),
                        url(r'^feeds/(?P<url>rss|atom)/$', 'blog.feeds.feed_by_name', name='feeds'),
                        url(r'^rpc/$', 'blog.rpc.call', name='rpc'),
                        )
# urls for blog
urlpatterns += patterns('blog.views',  
                        (r'^$', 'index'),
                        #tags
                        url(r'^tags/$','tags',name='tags'),
                        url(r'^tags/(?P<tagname>.*)/$','tags',name='tagname'),                        
                        url(r'^(\d{4})/(\d{1,2})/(\d{1,2})/(?P<postname>[^/]+)/$','post',name='post_name'),
                        url(r'^post/(?P<postid>(\d+))/comment$','post_comment',name='post_comment'),
                        #category view
                        url(r'^category/(?P<catid>\d+)/$','categoryView',name="category_id"),
                        url(r'^category/(?P<catname>[^/]+)/$','categoryView',name="category_name"),                        
                        (r'^(?P<year>\d{4})/(?P<month>(\d{1,2})?)/?(?P<date>(\d{1,2})?)/?$','dateposts'),
                        url(r'^(?P<pagename>\w+)/$','page',name='page'),                        
                        )
